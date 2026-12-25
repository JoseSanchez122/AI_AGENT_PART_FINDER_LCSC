import shutil
from mcp import StdioServerParameters
from smolagents import CodeAgent, LiteLLMModel, ToolCollection
from actualizar_catalogo import CATALOGO, actualizar_si_hace_falta

# --- El cerebro: tu Qwen local en Ollama (igual que antes) ---
model = LiteLLMModel(
    model_id="ollama_chat/qwen3.5:9b",
    api_base="http://localhost:11434",
    num_ctx=65536,
    temperature=0.3,          # más bajo = más preciso para datos técnicos
    reasoning_effort="high",
)

actualizar_si_hace_falta()

servidor = StdioServerParameters(
    command=shutil.which("jlcpcb-mcp"),
    args=[],
    env={"JLCPCB_DATABASE_PATH": str(CATALOGO)},
)

with ToolCollection.from_mcp(servidor, trust_remote_code=True, structured_output=True) as coleccion:
    utiles = ["jlcpcb_search_components", "jlcpcb_get_component_details"]
    herramientas = [t for t in coleccion.tools if t.name in utiles]
    print("Herramientas del agente:", [t.name for t in herramientas])

    INSTRUCCIONES = """Eres un asistente para buscar componentes electrónicos en LCSC/JLCPCB.
    Herramientas:
    - Usa jlcpcb_search_components para buscar componentes.
    - Usa jlcpcb_get_component_details para ver más detalles de una pieza en específico.
    Regla fija, en cada pieza muestra siempre:
    - Stock LCSC: <lcsc_retail_stock>
    - Stock ensamble JLCPCB: <jlc_assembly_stock>
    - Ensamble: "Basic (montada, sin cargo extra)" si basic es True, o "Extended (no montada, +$3 USD)" si basic es False."""

    agente = CodeAgent(
        tools=herramientas,
        model=model,
        max_steps=12,
        verbosity_level=1,
        additional_authorized_imports=["json"],
        instructions=INSTRUCCIONES,
    )

    tarea = """Encuentra los 3 reguladores LDO más baratos con salida FIJA de 5V y más de 1000 en stock.

    Pasos:
    1. Llama jlcpcb_search_components(query="LDO", output_voltage="5V", min_stock=1000, max_results=20).
    2. Convierte el resultado con json.loads.
    3. Descarta los que no sean de 5V (revisa mfr_part y la descripción).
    4. Ordena por el precio del primer escalón (pricing[0]["price"]) y toma los 3 primeros.
    6. Llama final_answer con una tabla de los 3."""

    respuesta = agente.run(tarea)
    print("\nAgente:", respuesta)