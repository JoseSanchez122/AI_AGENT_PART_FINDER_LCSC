import asyncio
import os
import shutil
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CARPETA = Path(__file__).parent / "datos"        # aquí vive el catálogo
CATALOGO = CARPETA / "components.sqlite"
NUEVO = CARPETA / "nuevo" / "components.sqlite"  # aquí se baja el nuevo
UN_DIA = 24 * 60 * 60                            # en segundos


async def descargar():
    # JLCPCB_DATABASE_PATH le dice a jlcpcb-mcp dónde guardar el catálogo
    servidor = StdioServerParameters(
        command=shutil.which("jlcpcb-mcp"),
        args=[],
        env={"JLCPCB_DATABASE_PATH": str(NUEVO)},
    )
    async with stdio_client(servidor) as (leer, escribir):
        async with ClientSession(leer, escribir) as sesion:
            await sesion.initialize()
            resultado = await sesion.call_tool("jlcpcb_refresh_database", {})
            if resultado.isError:
                raise RuntimeError(resultado.content[0].text)


def actualizar_si_hace_falta():
    # Si ya existe y tiene menos de 1 día, no hace nada
    if CATALOGO.exists():
        edad = time.time() - CATALOGO.stat().st_mtime
        if edad < UN_DIA:
            print(f"Catálogo al día (tiene {edad / 3600:.1f} horas).")
            return

    print("Descargando catálogo, tarda unos minutos...")
    NUEVO.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(descargar())
    os.replace(NUEVO, CATALOGO)                  # cambia el viejo por el nuevo
    print("Listo:", CATALOGO)


if __name__ == "__main__":
    actualizar_si_hace_falta()