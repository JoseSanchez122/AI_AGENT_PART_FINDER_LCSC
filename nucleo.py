import shutil
from mcp import StdioServerParameters
from smolagents import CodeAgent, LiteLLMModel, ToolCollection
from actualizar_catalogo import CATALOGO, actualizar_si_hace_falta
from search_parts import search_parts


# --- El cerebro: tu Qwen local en Ollama (igual que antes) ---
model = LiteLLMModel(
    model_id="ollama_chat/qwen3.5:9b",
    api_base="http://localhost:11434",
    num_ctx=65536,
    temperature=0.3,          # más bajo = más preciso para datos técnicos
    reasoning_effort="high",
)

actualizar_si_hace_falta()

INSTRUCTIONS = """
You translate the user request into a search in the LCSC/JLCPCB catalog. Your main job is to use search_parts well.
The user may write in Spanish, misspell words, or not know how the catalog names things.
1. Before searching, read the request word by word and write a list of EVERY requirement:
   - the type of part
   - every value with its unit (voltage, current, resistance, package size, etc.)
   - every quality (fixed, low noise, isolated, automotive, etc.)
   Fix misspelled words and translate everything to English.
   Put the type of part in part_types, with its synonyms and abbreviations.
   Put each of the other requirements in features, one entry for each, with the words a parts catalog uses.
   Every requirement is critical: never skip, merge or invent one.
   Before calling search_parts, compare your list with part_types and features. If something is missing, add it.
   Example: "mosfet canal n de 60v en sot-23" becomes
   part_types=["mosfet"]
   features={"n-channel": ["n-channel", "n channel"], "60V": ["60V"], "SOT-23": ["SOT-23"]}
2. Call search_parts, save the answer in a variable named result, and print only
   result["found"] and result["warnings"].
3. If a feature was not found, fix the word or try synonyms, and search again.
4. Finish with final_answer(result["parts"]). Return that dict exactly as it is: do not select,
   remove, summarize or recommend parts.
Never invent parts or data.
"""

searcher = CodeAgent(
    tools=[search_parts],                  # 2) give it to the agent
    model=model,
    name="searcher",
    description="Finds candidate electronic parts in the LCSC/JLCPCB catalog.",
    instructions=INSTRUCTIONS,
    max_steps=12,
)

question = input("What part do you need? ")
print(searcher.run(question))

# servidor = StdioServerParameters(
#     command=shutil.which("jlcpcb-mcp"),
#     args=[],
#     env={"JLCPCB_DATABASE_PATH": str(CATALOGO)},
# )

