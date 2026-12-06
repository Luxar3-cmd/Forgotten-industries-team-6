"""POST /voz/transcribir con Voxtral simulado: ninguna prueba toca la red."""
import io
import logging
import time
import wave

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.errores import ErrorNegocio, servicio_no_disponible
from app.llm import ClienteFalso
from app.main import crear_app
from app.modulos.voz import servicio

AUDIO = b"\x1aE\xdf\xa3 audio de mentira"  # no se decodifica: duracion_s queda en null
FRASE = "Voy de Quintero a Papudo con el Actros"


def wav(segundos: float, hz: int = 8000) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(b"\x00\x00" * int(hz * segundos))
    return b.getvalue()


def subir(c: TestClient, contenido: bytes, tipo: str | None = "audio/webm"):
    return c.post("/voz/transcribir", files={"audio": ("grabacion", contenido, tipo)} if tipo else {"audio": ("g", contenido)})


@pytest.fixture
def fake():
    return ClienteFalso(transcripcion=FRASE)


@pytest.fixture
def api(motor, fake):
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = fake
    with TestClient(app) as c:
        yield c


class ClienteQueFalla(ClienteFalso):
    """Falla las primeras `fallas` veces con el mismo error que da ClienteMistral."""

    def __init__(self, fallas: int, error: ErrorNegocio | None = None, **kw):
        super().__init__(**kw)
        self.fallas = fallas
        self.error = error or servicio_no_disponible("No pude escuchar el audio ahora.", "transcripcion_fallo")
        self.intentos = 0

    def transcribir_audio(self, audio, mime):
        self.intentos += 1
        if self.intentos <= self.fallas:
            raise self.error
        return super().transcribir_audio(audio, mime)


# --- caminos felices ----------------------------------------------------------------------

def test_transcribe_webm(api, fake):
    r = subir(api, AUDIO, "audio/webm")
    assert r.status_code == 200
    assert r.json() == {"texto": FRASE, "duracion_s": None}
    assert fake.audios == [(AUDIO, "audio/webm")]


def test_transcribe_mp4_de_safari(api, fake):
    r = subir(api, AUDIO, "audio/mp4")
    assert r.status_code == 200
    assert r.json()["texto"] == FRASE
    assert fake.audios[0][1] == "audio/mp4"


@pytest.mark.parametrize("tipo", ["audio/webm", "audio/ogg", "audio/mp4", "audio/m4a", "audio/mpeg", "audio/wav"])
def test_acepta_todos_los_formatos_de_la_lista(api, tipo):
    assert subir(api, AUDIO, tipo).status_code == 200


def test_m4a_se_manda_como_mp4_y_se_ignoran_los_parametros_del_tipo(api, fake):
    subir(api, AUDIO, "audio/m4a")
    subir(api, AUDIO, "audio/webm;codecs=opus")
    assert [m for _, m in fake.audios] == ["audio/mp4", "audio/webm"]


def test_devuelve_la_duracion_de_un_wav(api):
    r = subir(api, wav(1.5), "audio/wav")
    assert r.status_code == 200
    assert r.json()["duracion_s"] == pytest.approx(1.5, abs=0.01)


# --- rechazos antes de llamar a Mistral -----------------------------------------------------

def test_tipo_no_soportado_415(api, fake):
    r = subir(api, AUDIO, "audio/flac")
    assert r.status_code == 415
    assert r.json() == {"detalle": "Ese formato de audio no lo puedo leer.", "pregunta": None, "codigo": "audio_formato_no_soportado"}
    assert fake.audios == []


def test_sin_tipo_de_contenido_415(api, fake):
    r = subir(api, AUDIO, "application/octet-stream")
    assert r.status_code == 415
    assert fake.audios == []


def test_archivo_vacio_422(api, fake):
    r = subir(api, b"", "audio/webm")
    assert r.status_code == 422
    assert r.json()["pregunta"] == "No te escuché. ¿Me lo repites?"
    assert r.json()["codigo"] == "audio_vacio"
    assert fake.audios == []


def test_wav_de_menos_de_medio_segundo_422(api, fake):
    r = subir(api, wav(0.3), "audio/wav")
    assert r.status_code == 422
    assert r.json()["pregunta"] == "No te escuché. ¿Me lo repites?"
    assert r.json()["codigo"] == "audio_muy_corto"
    assert fake.audios == []


def test_mas_de_10_mb_413_sin_llamar_al_llm(api, fake):
    r = subir(api, b"\x00" * (servicio.MAX_BYTES + 1), "audio/webm")
    assert r.status_code == 413
    assert r.json()["codigo"] == "audio_muy_pesado"
    assert fake.audios == []


def test_justo_10_mb_si_pasa(api, fake):
    assert subir(api, b"\x00" * servicio.MAX_BYTES, "audio/webm").status_code == 200
    assert len(fake.audios) == 1


def test_falta_el_campo_audio_422(api):
    r = api.post("/voz/transcribir", data={"otro": "x"})
    assert r.status_code == 422
    assert r.json()["codigo"] == "datos_invalidos"


# --- texto sin contenido ---------------------------------------------------------------------

@pytest.mark.parametrize("texto", ["eh", "", "   ", "... ,", "12 34", "hmm."])
def test_ruido_422(motor, texto):
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = ClienteFalso(transcripcion=texto)
    with TestClient(app) as c:
        r = subir(c, AUDIO)
    assert r.status_code == 422
    assert r.json() == {
        "detalle": "Había mucho ruido.",
        "pregunta": "¿Me lo repites más cerca del teléfono?",
        "codigo": "audio_ruido",
    }


def test_dos_palabras_ya_alcanzan(motor):
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = ClienteFalso(transcripcion="a Quintero")
    with TestClient(app) as c:
        assert subir(c, AUDIO).status_code == 200


# --- Mistral caído o lento -------------------------------------------------------------------

def test_timeout_503(motor, monkeypatch):
    class Lento(ClienteFalso):
        def transcribir_audio(self, audio, mime):
            time.sleep(0.5)
            return FRASE

    monkeypatch.setattr(servicio, "TIMEOUT_S", 0.05)
    lento = Lento()
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = lento
    with TestClient(app) as c:
        r = subir(c, AUDIO)
    assert r.status_code == 503
    assert r.json() == {"detalle": "Me quedé sin conexión.", "pregunta": "¿Lo intentamos de nuevo?", "codigo": "sin_conexion"}


def test_falla_dos_veces_503_con_un_solo_reintento(motor):
    cliente = ClienteQueFalla(fallas=99, transcripcion=FRASE)
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = cliente
    with TestClient(app) as c:
        r = subir(c, AUDIO)
    assert r.status_code == 503
    assert r.json()["codigo"] == "sin_conexion"
    assert cliente.intentos == 2


def test_falla_una_vez_y_el_reintento_funciona(motor):
    cliente = ClienteQueFalla(fallas=1, transcripcion=FRASE)
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = cliente
    with TestClient(app) as c:
        r = subir(c, AUDIO)
    assert r.status_code == 200
    assert r.json()["texto"] == FRASE
    assert cliente.intentos == 2


def test_sin_clave_no_se_reintenta_ni_se_disfraza_de_503(motor):
    error = servicio_no_disponible("Me falta conectar la voz. Avísale a quien arma la app.", "voz_sin_clave")
    cliente = ClienteQueFalla(fallas=99, error=error)
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = cliente
    with TestClient(app) as c:
        r = subir(c, AUDIO)
    assert r.status_code == 502
    assert r.json()["codigo"] == "voz_sin_clave"
    assert cliente.intentos == 1


# --- privacidad ------------------------------------------------------------------------------

def test_los_logs_no_llevan_el_texto_y_el_audio_no_se_guarda(api, caplog, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with caplog.at_level(logging.DEBUG, logger="fletazo.voz"):
        assert subir(api, AUDIO).status_code == 200
    registro = "\n".join(caplog.messages)
    assert "ok" in registro and f"{len(FRASE)} caracteres" in registro
    assert "Quintero" not in registro and "Papudo" not in registro
    assert list(tmp_path.iterdir()) == []


def test_contar_palabras():
    assert servicio.contar_palabras("eh") == 1
    assert servicio.contar_palabras("el Actros") == 2
    assert servicio.contar_palabras("1 2 3 ...") == 0


def test_hablar_devuelve_mp3_y_si_la_voz_falla_avisa_con_502(api, monkeypatch):
    from servicios import habla

    c = api
    monkeypatch.setattr(habla, "sintetizar", lambda texto: b"ID3audio")
    r = c.post("/voz/hablar", json={"texto": "Te quedan $ 49.899"})
    assert r.status_code == 200 and r.content == b"ID3audio" and r.headers["content-type"] == "audio/mpeg"

    def falla(texto):
        raise habla.ErrorHabla("Falta ELEVENLABS_API_KEY")
    monkeypatch.setattr(habla, "sintetizar", falla)
    r = c.post("/voz/hablar", json={"texto": "hola"})
    assert r.status_code == 502 and r.json()["codigo"] == "voz_sin_audio"


# --- respuestas de una palabra -----------------------------------------------------------------
# «sí» o «dale» valen solo si la app hizo una pregunta: sin pregunta, un ruido transcrito como «ya»
# no debe confirmar nada.

@pytest.mark.parametrize("texto", ["Sí.", "¡Dale!", "no", "Ya"])
def test_una_palabra_vale_si_la_app_hizo_una_pregunta(motor, texto):
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = ClienteFalso(transcripcion=texto)
    with TestClient(app) as c:
        con = c.post("/voz/transcribir", files={"audio": ("g", AUDIO, "audio/webm")}, data={"espera_respuesta": "true"})
        sin = subir(c, AUDIO)
    assert con.status_code == 200 and con.json()["texto"] == texto
    assert sin.status_code == 422 and sin.json()["codigo"] == "audio_ruido"


def test_una_palabra_fuera_de_la_lista_sigue_siendo_ruido(motor):
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = ClienteFalso(transcripcion="hmm")
    with TestClient(app) as c:
        r = c.post("/voz/transcribir", files={"audio": ("g", AUDIO, "audio/webm")}, data={"espera_respuesta": "true"})
    assert r.status_code == 422
