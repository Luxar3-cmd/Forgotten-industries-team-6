"""Formato único de error: {"detalle": str, "pregunta": str | null, "codigo": str}.

Los textos van en la voz de la marca: tú, «plata» y «viaje», sin «error», sin «por favor»
y sin signos de exclamación. `pregunta` se usa cuando el siguiente paso es que el camionero
hable («Dime origen, paradas y fecha.»).
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as HTTPExceptionStarlette

from .esquemas import ErrorRespuesta

TEXTO_NO_ENTENDI = "No te entendí, ¿me lo repites?"


class ErrorNegocio(Exception):
    def __init__(self, status: int, detalle: str, codigo: str, pregunta: str | None = None, id: int | None = None):
        super().__init__(detalle)
        self.status = status
        self.detalle = detalle
        self.codigo = codigo
        self.pregunta = pregunta
        self.id = id

    def a_respuesta(self) -> ErrorRespuesta:
        return ErrorRespuesta(detalle=self.detalle, pregunta=self.pregunta, codigo=self.codigo, id=self.id)


def datos_faltantes(detalle: str, pregunta: str | None = None, codigo: str = "datos_faltantes") -> ErrorNegocio:
    """422: falta un dato o no se entendió."""
    return ErrorNegocio(422, detalle, codigo, pregunta)


def no_entendi() -> ErrorNegocio:
    """422: el modelo no devolvió algo válido tras reintentar."""
    return ErrorNegocio(422, TEXTO_NO_ENTENDI, "no_entendi")


def no_existe(detalle: str, codigo: str = "no_existe") -> ErrorNegocio:
    """404."""
    return ErrorNegocio(404, detalle, codigo)


def estado_invalido(detalle: str, codigo: str = "estado_invalido") -> ErrorNegocio:
    """409."""
    return ErrorNegocio(409, detalle, codigo)


def sin_cotizaciones_gratis() -> ErrorNegocio:
    """402: se acabaron las cotizaciones gratis."""
    return ErrorNegocio(
        402,
        "Se acabaron tus 3 cotizaciones gratis. El plan cuesta $35.000 al mes.",
        "sin_cotizaciones_gratis",
        "¿Quieres suscribirte para seguir cotizando?",
    )


def servicio_no_disponible(detalle: str, codigo: str = "servicio_no_disponible") -> ErrorNegocio:
    """502: falló un servicio externo (ORS, CNE, Mistral). No está en la lista de códigos del
    prompt 00; se agrega porque no es un dato del camionero ni un estado del viaje."""
    return ErrorNegocio(502, detalle, codigo)


def _json_error(status: int, detalle: str, codigo: str, pregunta: str | None = None,
                id: int | None = None) -> JSONResponse:
    cuerpo = ErrorRespuesta(detalle=detalle, pregunta=pregunta, codigo=codigo, id=id)
    contenido = cuerpo.model_dump()
    if id is None:  # `id` solo aparece cuando el viaje quedó guardado
        contenido.pop("id")
    return JSONResponse(status_code=status, content=contenido)


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(ErrorNegocio)
    async def _negocio(_: Request, e: ErrorNegocio) -> JSONResponse:
        return _json_error(e.status, e.detalle, e.codigo, e.pregunta, e.id)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, e: RequestValidationError) -> JSONResponse:
        campos = sorted({str(err["loc"][-1]) for err in e.errors() if err.get("loc")})
        detalle = "Me faltan datos o no los entendí."
        if campos:
            detalle = f"Me falta o no entendí: {', '.join(campos)}."
        return _json_error(422, detalle, "datos_invalidos")

    @app.exception_handler(HTTPExceptionStarlette)
    async def _http(_: Request, e: HTTPExceptionStarlette) -> JSONResponse:
        if e.status_code == 404:
            return _json_error(404, "No encontré eso.", "no_existe")
        if e.status_code == 405:
            return _json_error(405, "Eso no se hace por ahí.", "metodo_no_permitido")
        return _json_error(e.status_code, "No pude con eso.", "http_" + str(e.status_code))
