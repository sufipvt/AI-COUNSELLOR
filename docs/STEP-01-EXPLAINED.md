# Step 1 explained: every file, every line

Read this with the code open next to it. By the end you should be able to explain the whole skeleton without looking.

## The big picture first

The bot is a **flowchart that runs** (a LangGraph graph). A question goes in one end, passes through 5 boxes, and an answer comes out the other end.

```
question -> clean_question -> route -> fetch -> write_answer -> fact_check -> answer
```

We split the code into small files, **one file per job**, so each file is short and easy to find:

| File | Its one job |
| --- | --- |
| `app/llm.py` | Creates the AI model |
| `app/state.py` | Defines the notebook (state) that travels through the boxes |
| `app/prompts.py` | Holds all the text we send to the AI |
| `app/nodes.py` | The 5 boxes (plain Python functions) |
| `app/graph.py` | Connects the boxes with arrows |
| `app/main.py` | A web server so the website can talk to the bot |
| `ask.py` | Lets you try the bot from the terminal |
| `tests/test_nodes.py` | Automatic checks that the boxes work |

**Interview line:** "I split the bot by responsibility: model, state, prompts, nodes, graph and API. Each file has one job, so I can change the model or a prompt without touching the graph."

---

## `.gitignore`

```
.env
venv/
.venv/
__pycache__/
.ipynb_checkpoints/
```

A list of files Git should **never upload**.
- `.env` holds your secret Groq key. If it reaches GitHub, anyone can use your key.
- `venv/` is the installed libraries. They're big, and anyone can reinstall them from `requirements.txt`.
- `__pycache__/` and `.ipynb_checkpoints/` are temporary files Python and Jupyter make by themselves.

## `.env.example`

```
GROQ_API_KEY=your-groq-key-here
GROQ_MODEL=openai/gpt-oss-20b
```

A **template** for `.env`, without the real key. It *is* uploaded to GitHub, so anyone who clones the repo knows which settings they need. You copy it to `.env` and put your real key in.

**Why the model name is here and not in the code:** to switch to a paid model later, you change this one line. No code changes.

## `requirements.txt`

```
langgraph        the flowchart library
langchain-groq   lets LangChain/LangGraph talk to Groq
python-dotenv    reads the .env file
pydantic         typed data classes (our state, and the API request)
fastapi          the web server
uvicorn          the program that runs the FastAPI server
pytest           runs the tests
```

`pip install -r requirements.txt` installs all of them at once.

---

## `app/__init__.py`

An **empty file**. It tells Python "the `app` folder is a package", so other files can write `from app.nodes import ...`. Empty is correct.

---

## `app/llm.py`

```python
import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq
```
- `os` lets us read environment variables (settings).
- `load_dotenv` reads the `.env` file.
- `ChatGroq` is the class that talks to Groq's models.

```python
load_dotenv()
```
Reads `.env` and puts `GROQ_API_KEY` and `GROQ_MODEL` into the environment. `ChatGroq` finds `GROQ_API_KEY` there by itself, which is why we never pass the key in code.

```python
llm = ChatGroq(model=os.getenv("GROQ_MODEL"))
```
Creates the model **once**. Every other file imports this same `llm`.

**Why one file for the model:** if we move to a paid model (for example Claude Haiku), only this file and `.env` change. The boxes never know which company's model they're using.

---

## `app/state.py`

```python
from pydantic import BaseModel

class CounsellorState(BaseModel):
    question: str = ""
    route: str = ""
    facts: str = ""
    answer: str = ""
    check_passed: bool = False
```

The **state** is the notebook that travels through the flowchart. Every box can read it and write in it.

| Field | Who writes it | What it holds |
| --- | --- | --- |
| `question` | you (the input), then `clean_question` | The student's question |
| `route` | `route` | `"data"` or `"rules"` |
| `facts` | `fetch` | The checked facts we found |
| `answer` | `write_answer` | The reply |
| `check_passed` | `fact_check` | `True` if every number is backed by a fact |

- `BaseModel` (from pydantic) checks the types for us. If something puts a number into `question`, we get a clear error instead of a silent bug.
- `= ""` and `= False` are **default values**, so we can start the graph with only the question.

**Interview line:** "The state is a typed pydantic model. Each node reads it and updates only its own fields, so I can see exactly which step produced which value."

---

## `app/prompts.py`

All the text we send to the AI lives here. Three things:

**`ROUTE_PROMPT`** asks the AI to label the question with one word, `data` or `rules`. `{question}` is a **placeholder**: later, `.format(question=...)` puts the real question in its place.

**`ANSWER_PROMPT`** tells the AI to:
- answer only from the facts,
- not add any number that isn't in the facts,
- never say a foreign college is "NMC approved", and never promise admission (our ground rules),
- end with the checked date.

It has two placeholders: `{facts}` and `{question}`.

**`NO_ANSWER`** is the fixed reply when we have no facts. It's honest ("I don't have a checked answer"), and it offers a counsellor instead of guessing.

**Why a separate file:** prompts change often. Keeping them in one place means you tune the wording without touching the logic.

---

## `app/nodes.py` (the 5 boxes)

```python
import re
from app.llm import llm
from app.state import CounsellorState
from app.prompts import ROUTE_PROMPT, ANSWER_PROMPT, NO_ANSWER
```
- `re` is Python's built-in regex library, used to find numbers in text.
- The rest brings in our model, our state and our prompts from the other files.

Every box follows the same pattern: **take the state, change one or two fields, return the state.**

### Box 1: `clean_question`

```python
def clean_question(state: CounsellorState):
    state.question = state.question.strip()
    return state
```
`.strip()` removes spaces at the start and end: `"   What is MBBS?  "` becomes `"What is MBBS?"`. Later this box will also block abuse and prompt-injection attempts.

### Box 2: `route`

```python
prompt = ROUTE_PROMPT.format(question=state.question)
```
Fills the `{question}` placeholder with the real question.

```python
label = llm.invoke(prompt).content.strip().lower()
```
Read it left to right:
- `llm.invoke(prompt)` sends the prompt to Groq and gets a message back.
- `.content` is the text inside that message.
- `.strip()` removes spaces and newlines.
- `.lower()` turns `"Data"` into `"data"`, so it's easy to compare.

```python
if label not in ["data", "rules"]:
    label = "rules"
```
**Never trust the AI blindly.** If it replies with something unexpected ("Data question!" or "fees"), we pick a safe default. `rules` is safer because that path never shows a database number.

```python
state.route = label
return state
```
Writes the label into the notebook.

### Box 3: `fetch`

```python
state.facts = ""
return state
```
Empty on purpose for now. Step 3 adds website tools here (fees, duration), and step 4 adds document search (NMC rules). Building the box early means the flowchart's shape is already final.

### Box 4: `write_answer`

```python
if state.facts == "":
    state.answer = NO_ANSWER
    return state
```
**No facts means no AI call.** If we found nothing, we don't let the AI make something up. This also saves money, because no LLM call happens.

```python
prompt = ANSWER_PROMPT.format(facts=state.facts, question=state.question)
state.answer = llm.invoke(prompt).content
return state
```
If we have facts, the AI writes a friendly reply using only them.

### Box 5: `fact_check`

```python
numbers = re.findall(r"\d+", state.answer)
```
`\d+` means "one or more digits in a row". For `"The fee is 30 lakh for 6 years"`, it finds `["30", "6"]`.

```python
state.check_passed = True
for n in numbers:
    if n not in state.facts:
        state.check_passed = False
return state
```
Start by assuming the answer is fine. Then, for each number in the answer, if it's **not** in our facts, the AI invented it, so the check fails.

**Why plain Python and not another AI call:** it's free, instant, and gives the same result every time. An AI checking an AI can make mistakes too.

**Known weakness (fixed in a later step):** it compares text, so `"1"` passes if the facts contain `"1 Nov"`. Good enough for now.

**Interview line:** "The model never decides facts. If fetch finds nothing, we skip the LLM. If it does write an answer, a deterministic Python check makes sure every number appears in the retrieved facts."

---

## `app/graph.py`

```python
from langgraph.graph import StateGraph, START, END
```
- `StateGraph` is the flowchart builder.
- `START` and `END` are the special entry and exit points.

```python
graph = StateGraph(CounsellorState)
```
"Build a flowchart whose notebook is `CounsellorState`."

```python
graph.add_node("clean_question", clean_question)
...
```
Each `add_node` puts a box in the flowchart: a **name** (text) and the **function** that runs.

```python
graph.add_edge(START, "clean_question")
graph.add_edge("clean_question", "route")
...
graph.add_edge("fact_check", END)
```
Each `add_edge` is an arrow: "after this box, run that box". This is a **sequential** graph: one straight line.

```python
counsellor = graph.compile()
```
`compile()` checks the flowchart is valid (no box without arrows, and so on) and turns it into something you can run with `.invoke(...)`.

**Coming in step 2:** the arrow after `route` becomes a **conditional edge**, so `data` questions go to the website tools and `rules` questions go to document search.

---

## `app/main.py` (the web server)

```python
from fastapi import FastAPI
from pydantic import BaseModel
from app.graph import counsellor

app = FastAPI()
```
Creates the web server and imports our compiled graph.

```python
class ChatRequest(BaseModel):
    question: str
```
The shape of what the website must send: `{"question": "..."}`. If it sends something else, FastAPI rejects it automatically with a clear error.

```python
@app.get("/health")
def health():
    return {"status": "ok"}
```
A tiny "are you alive?" page. Servers and monitoring tools call it to check the bot is running.

```python
@app.post("/chat")
def chat(request: ChatRequest):
    result = counsellor.invoke({"question": request.question})
    return {
        "answer": result["answer"],
        "route": result["route"],
        "check_passed": result["check_passed"],
    }
```
- `@app.post("/chat")` means "when someone POSTs to `/chat`, run this function".
- We run the graph with the question.
- `invoke` returns the final state as a dictionary, and we send back the 3 fields the website needs.

To try it: `uvicorn app.main:app --reload`, then open `http://127.0.0.1:8000/docs`. FastAPI makes a test page for you automatically.

---

## `ask.py`

```python
question = input("Ask a question: ")
result = counsellor.invoke({"question": question})
print("route:", result["route"])
...
```
The quickest way to test: type a question in the terminal and see the route, the answer and the check result. No server needed.

---

## `tests/test_nodes.py`

Tests are small programs that check your code works. Run them all with `pytest`.

```python
def test_clean_question_removes_spaces():
    state = CounsellorState(question="   What is MBBS?   ")
    result = clean_question(state)
    assert result.question == "What is MBBS?"
```
- Make a state by hand.
- Run one box.
- `assert` means "this must be true, or the test fails".

The other two tests check that `fact_check` **passes** when the numbers are in the facts, and **fails** on a made-up number (45 when the facts say 30).

**Why we only test these boxes:** they don't call the AI, so they're free, fast and give the same result every time. We'll test AI boxes with evals later.

---

## The folders that are empty for now

| Folder | Filled in | What goes there |
| --- | --- | --- |
| `data/` | now | `colleges.csv`, the 41 researched colleges (not verified yet) |
| `mock_api/` | step 3 | A fake website API built from that CSV |
| `rag/` | step 4 | Load, split and search the official NMC/NTA/MCC documents |
| `evals/` | step 7 | The exam: real questions with the right answers |
| `notebooks/` | any time | Your playground. Try things in Jupyter, then move working code into `app/` |

---

## Check yourself (say the answers out loud, as if in an interview)

1. Walk me through what happens when a student asks "What is the fee at Kazan?"
2. Why is the model name in `.env` and not in the code?
3. What does `route` do if the AI replies "Fees question"? Why that choice?
4. Why does `write_answer` skip the AI when there are no facts?
5. Why is the fact check plain Python?
6. What does `graph.compile()` do?
7. What's the difference between `.gitignore` and `.env.example`?

If any of these feels shaky, tell me which one and I'll explain it another way.
