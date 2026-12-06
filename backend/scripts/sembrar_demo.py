"""Carga el perfil de la demo (data/perfil_demo.json) si la base no tiene uno.

En un servidor nuevo (Render) la base SQLite parte vacía y sin perfil no se puede cotizar. Si ya
hay un perfil, no lo toca. Uso, desde backend/: python -m scripts.sembrar_demo
"""
import json

from sqlmodel import Session

from app.config import DATOS, Config
from app import modelos  # noqa: F401  (registra las tablas)
from app.db import crear_motor, crear_tablas
from app.modelos import Camionero
from app.modulos.perfil.esquemas import Perfil
from app.modulos.perfil.servicio import CAMIONERO_ID, guardar_perfil


def main() -> None:
    config = Config.cargar()
    motor = crear_motor(config.db_url)
    crear_tablas(motor)
    with Session(motor) as sesion:
        if sesion.get(Camionero, CAMIONERO_ID) is not None:
            print("sembrar_demo: ya hay un perfil; no lo toco.")
            return
        perfil = Perfil.model_validate(json.loads((DATOS / "perfil_demo.json").read_text()))
        guardar_perfil(sesion, config, perfil)
        print("sembrar_demo: perfil de la demo cargado.")


if __name__ == "__main__":
    main()
