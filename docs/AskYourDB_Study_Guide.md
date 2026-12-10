---
title: "AskYourDB — A Complete Study Guide"
subtitle: "Understand the project in depth, from the basics to the interview room"
---

# How to use this guide

This guide teaches you the AskYourDB project from the ground up. It does not assume you already know databases, SQL, LLMs or Streamlit.

It is built in layers. Each layer uses only ideas from the layers before it:

| Part | What you learn | Why it comes here |
|---|---|---|
| 1. The big picture | What the app does, in one page | You need the map before the streets |
| 2. Foundations | Databases, SQL, LLMs, prompts, structured output, parsing, Streamlit | Every later part uses these words |
| 3. One question, start to finish | A single question traced through every file | Shows how the pieces connect |
| 4. File by file | Every file: purpose, key code, settings, links to other files | The detailed reference |
| 5. Safety design | All the checks that stop bad SQL | A favourite interview topic |
| 6. Testing and evaluation | How accuracy was measured, and why it is believable | The second favourite interview topic |
| 7. Design choices and alternatives | Why it was built this way, what else could work | Shows judgement, not just knowledge |
| 8. Known weaknesses | Honest limits of the current code | Interviewers respect this |
| 9. Interview preparation | Pitch, question bank with model answers | Practise out loud |
| Glossary | Every term in one place | Quick lookup |

**Tip:** each section ends with a short box called **"Say it in an interview"**. If you can say those boxes in your own words, you understand the project.


# Part 1 — The big picture

## 1.1 What the app does, in one sentence

**AskYourDB lets a person ask a question about a database in plain English, turns that question into a SQL query using an AI model, checks the query is safe, runs it, and shows the answer, the SQL and the raw result.**

Example:

> You type: *"Which customer has placed the most orders?"*
>
> The app writes SQL, runs it on the database, and replies: *"Customer X placed the most orders, with 7."* On the right, it shows the SQL it ran and the table of results.

## 1.2 Why this is a useful thing to build

Most business data lives in databases. To get answers out, you need SQL, a special query language. Many people (managers, analysts, support staff) do not know SQL. AskYourDB acts as a translator between plain English and SQL.

This general problem is called **Text-to-SQL** or **natural language interface to databases (NLIDB)**. It is an active research and industry area.

## 1.3 What makes this project more than a demo

A basic Text-to-SQL demo is about 20 lines: send the question to an AI, run whatever comes back. That is dangerous and unreliable. AskYourDB adds the parts a real tool needs:

1. **Structured output.** The AI must reply in a strict JSON format, so the app can reliably pull out the SQL.
2. **Safety checks.** SQL is parsed into a tree and inspected. Structure changes (like `DROP TABLE`) are blocked. Writes (`INSERT`, `UPDATE`, `DELETE`) are never run without the user confirming. `UPDATE` and `DELETE` must have a `WHERE` condition.
3. **Self-correction.** If the SQL fails, the error is sent back to the AI, which tries again (up to 3 tries in total).
4. **A tie check.** If you ask for "the most" and the AI uses `LIMIT 1`, a tie could be hidden. The app catches this and asks the AI to fix it.
5. **Follow-up questions.** "What about last month?" is rewritten into a full question using recent history.
6. **Forms for changes.** Creating tables, adding columns, inserting and updating rows go through forms, not the AI, so values cannot be invented.
7. **Measured accuracy.** Two evaluation sets with reference answers measure how often the app is right.

## 1.4 The whole system in one picture

```text
                      ┌───────────────────────────────┐
  You type a question │   Streamlit web page (ui/)     │
  ───────────────────►│  Assistant | Schema | Upload   │
                      └──────────────┬────────────────┘
                                     │ process_question()
                                     ▼
                     Is it a "make a change" request?
                     (create table / add column / insert / update)
                        │yes                        │no
                        ▼                           ▼
                 Show a FORM               Rewrite follow-up question
                 (no AI writes SQL)        using recent history (AI)
                        │                           │
                        │                           ▼
                        │                  Generate SQL (AI, strict JSON)
                        │                           │
                        │                           ▼
                        │                  Safety checks (sqlglot parser)
                        │                    │blocked   │write    │read
                        │                    ▼          ▼         ▼
                        │                 explain   confirm   tie check
                        │                 to user   panel     → run on SQLite
                        │                                     → retry on error
                        ▼                                         │
                 Preview SQL → user confirms → run                ▼
                                                     AI writes a 1–2 sentence answer
                                                                  │
                                                                  ▼
                                    Save Q + SQL + answer to conversation_history.db
```

## 1.5 The folder map

```text
AskYourDB/
├── app.py                      ← Entry point. Builds the page and the three tabs.
├── core/                       ← The "brain". No page layout here.
│   ├── text_to_sql.py          ← AI calls, SQL checks, retries, database helpers
│   ├── structured_output.py    ← Forces the AI to return strict JSON; retries format errors
│   └── conversation_store.py   ← Saves and loads chat history (its own SQLite file)
├── ui/                         ← The "face". What the user sees.
│   ├── state.py                ← Session memory + the question router
│   ├── styles.py               ← CSS (fonts, colours, panel styling)
│   ├── sql_render.py           ← Colours SQL keywords; builds the result table
│   └── tabs/
│       ├── assistant_tab.py    ← Chat panel + result/forms panel
│       ├── schema_tab.py       ← Shows tables, columns, keys
│       └── upload_tab.py       ← Upload your own .db file
├── scripts/                    ← One-off scripts to build the sample databases
├── data/                       ← ecommerce.db (default) and library_demo.db
├── tests/                      ← Unit tests + two accuracy evaluations + browser test
├── .streamlit/config.toml      ← Dark theme colours
├── requirements.txt            ← Python libraries and pinned versions
└── .env.example                ← Template for the GROQ_API_KEY secret
```

**The key idea:** `core/` knows nothing about the web page, and `ui/` does not talk to the AI directly. `ui/` calls functions in `core/`. This **separation of concerns** means you can test `core/` without a browser, and the evaluation scripts can reuse `core/` exactly as the app does.

> **Say it in an interview**
>
> "AskYourDB is a Text-to-SQL app. You ask a question in English, an LLM on Groq writes SQLite, and before running it I parse it with sqlglot to block structural changes, multi-statement injections and unconfirmed writes. Read queries run with an automatic error-feedback retry and a check for `LIMIT` hiding ties. I measured it on two custom sets: 70% first-try and 100% after retries on 30 development questions, and 75% / 85% on 20 new questions on a different database."

# Part 2 — Foundations (the concepts, from zero)

Read this part slowly. Every later part uses these ideas.

## 2.1 What is a database? What is SQLite?

A **database** stores data in **tables**. A table looks like a spreadsheet:

| customer_id | name | city |
|---|---|---|
| 1 | Asha Patel | Mumbai |
| 2 | Ravi Kumar | Pune |

- Each **row** is one record (one customer).
- Each **column** is one property (name, city).
- Each column has a **type**: `INTEGER` (whole number), `REAL` (decimal), `TEXT`, and so on.

**SQLite** is a database that lives in a single file (for example `data/ecommerce.db`). There is no separate server to install. Python includes it through the built-in `sqlite3` module.

*Why SQLite for this project:* zero setup, one file you can upload, perfect for a portfolio app and for a demo hosted on Streamlit Cloud. *Trade-off:* it is not built for many people writing at the same time. A company would use PostgreSQL or MySQL.

### Primary keys and foreign keys

- A **primary key (PK)** is a column that uniquely identifies each row, like `customer_id`. No two customers share an id.
- A **foreign key (FK)** is a column that points to a primary key in another table. `orders.customer_id` points to `customers.customer_id`. It says *"this order belongs to that customer"*.

This is how tables are **related**. The sample database has four related tables:

```text
customers (customer_id PK, name, email, city, signup_date)
    ▲
    │ orders.customer_id → customers.customer_id
orders (order_id PK, customer_id FK, order_date, status)
    ▲
    │ order_items.order_id → orders.order_id
order_items (order_item_id PK, order_id FK, product_id FK, quantity, unit_price)
    │
    ▼ order_items.product_id → products.product_id
products (product_id PK, name, category, price)
```

**Important SQLite quirk:** SQLite does **not** check foreign keys unless you turn it on for each connection with `PRAGMA foreign_keys = ON`. The project does this in `get_connection()` for every write. Without it, you could add an order for customer 999 who does not exist.

## 2.2 What is SQL?

**SQL** (Structured Query Language) is how you ask a database for data or change it.

```sql
SELECT name FROM customers WHERE city = 'Pune';
```

Read it as: *"Give me the `name` column from the `customers` table, but only rows where `city` is Pune."*

The main statement types, and how AskYourDB treats each one:

| Statement | What it does | How AskYourDB treats it |
|---|---|---|
| `SELECT` / `WITH ... SELECT` | Reads data | Runs automatically (after checks) |
| `INSERT` | Adds rows | AI-generated: needs confirmation. Form: preview then confirm |
| `UPDATE` | Changes rows | Needs confirmation **and** a `WHERE` condition |
| `DELETE` | Removes rows | Needs confirmation **and** a `WHERE` condition |
| `CREATE`, `DROP`, `ALTER`, `TRUNCATE` | Changes the table structure | Blocked if the AI writes it. Only `CREATE TABLE` and `ADD COLUMN` are allowed, through forms |

### SQL ideas you will see in this project

- **JOIN** — combine two tables using a key. `orders JOIN customers ON orders.customer_id = customers.customer_id`.
- **LEFT JOIN** — keep every row from the left table even if nothing matches. Used to find "customers who never ordered".
- **GROUP BY** — group rows, then count or sum per group. "Orders per status".
- **HAVING** — filter groups (like `WHERE`, but after grouping).
- **Subquery / CTE (`WITH`)** — a query inside a query, or a named temporary result. Makes complex queries readable.
- **Window functions** (`RANK()`, `ROW_NUMBER()`, `LAG()`) — calculate across related rows without collapsing them. `RANK() OVER (ORDER BY total DESC)` gives 1 to the top, and ties share the same rank.
- **LIMIT** — return only the first N rows.

### The tie problem (very important for this project)

Question: *"Which customer placed the most orders?"*

Naive SQL:

```sql
SELECT customer_id FROM orders GROUP BY customer_id ORDER BY COUNT(*) DESC LIMIT 1;
```

If two customers are tied with 7 orders each, `LIMIT 1` returns only one of them, chosen arbitrarily. The answer **looks** correct but is **incomplete**. The project fixes this two ways: the prompt tells the AI to use `RANK()` and keep rank 1, and a code check catches `LIMIT` on such questions and asks the AI to retry.

## 2.3 What is an LLM?

A **Large Language Model (LLM)** is a neural network trained on huge amounts of text to predict the next piece of text (a **token**, roughly a word or part of a word). Because it has seen a lot of SQL and English, it can translate between them when asked.

Key facts you must understand:

1. **It predicts, it does not look things up.** It can write SQL that looks right but uses a column that does not exist. This is called **hallucination**. That is why the app checks the SQL against the real schema.
2. **It only knows what you tell it.** The model has never seen *your* database. The app sends the table definitions in the prompt (this is called **schema grounding**).
3. **Its output is text.** You must extract the SQL from that text reliably. That is why structured output exists (section 2.5).

### Temperature

LLMs choose each next token from a probability list. **Temperature** controls randomness:

- `temperature = 0` → nearly always pick the most likely token. Same input gives (almost) the same output.
- higher (e.g. 0.8) → more varied, more "creative".

**AskYourDB uses `temperature=0`.** *Why:* SQL has one correct meaning. Creativity only adds risk. It also makes evaluation repeatable: running the test set twice gives similar results. *If you raised it:* answers would vary run to run, accuracy would usually drop, and bugs would be hard to reproduce.

### Groq and the model

- **Groq** is a company that runs open-weight models on its own fast chips. You call it over the internet with an API key.
- The code uses the model id `qwen/qwen3.8-27b` (an open-weight Qwen model) for both SQL writing and summaries.

*Why Groq (likely reasoning):* a free tier for a portfolio project, very fast responses (good for a chat app), and support for strict JSON-schema output. *Trade-off:* free-tier rate limits (this is why the evaluations wait 12 seconds between questions) and your data is sent to a third party.

## 2.4 What is a prompt? What is prompt engineering?

A **prompt** is the text you send the LLM. **Prompt engineering** is writing that text so the model behaves the way you need.

The SQL prompt in this project has four parts:

1. **Role:** "You are a SQLite expert." — sets the dialect (SQLite has different date functions from PostgreSQL).
2. **Rules:** no unnecessary `LIMIT`, don't `SELECT *`, quote column names, don't invent columns, use `date('now')` for today.
3. **Extra rules (`CUSTOM_SUFFIX`):** use `RANK()` for "the most", wrap `HAVING` counts in an outer `COUNT(*)`, compute window functions in a subquery before filtering. These were added because the model made these exact mistakes during development.
4. **Context:** the real table definitions and the question.

This style — giving instructions plus the schema, but no examples — is called **zero-shot prompting with schema grounding**. Adding solved examples would be **few-shot prompting** (see Part 7).

## 2.5 Structured output (JSON schema)

If you just ask an LLM for SQL, it might reply:

> Sure! Here's the query:
> \`\`\`sql SELECT ... \`\`\`
> This works because...

Pulling the SQL out of that is fragile. **Structured output** forces the reply into a fixed shape, for example:

```json
{"sql": "SELECT name FROM customers"}
```

How AskYourDB does it, in three layers:

1. **Pydantic model** — a Python class describing the shape: `class SQLGenerationResult(BaseModel): sql: str`.
2. **Provider-side constraint** — the class is turned into a **JSON Schema** and sent to Groq with `strict: True`. Groq then constrains the model's output to match.
3. **Local validation** — when the reply arrives, Pydantic checks it again with `strict=True` (a number is not accepted where a string is expected).

*Why check twice?* Never fully trust an external service. If the provider's constraint fails or changes, the local check still catches bad output. This is called **defense in depth**.

## 2.6 Parsing and the AST (how the app "reads" SQL)

To check SQL safely, you cannot just search the text. For example, checking "does the text contain `DROP`?" fails on a column named `dropoff_date`, and misses tricks.

Instead, the app **parses** the SQL. Parsing turns text into a tree called an **AST (Abstract Syntax Tree)**:

```text
SELECT name FROM customers WHERE city = 'Pune'

            Select
           /   |   \
     columns  from  where
        |      |      |
      name  Table:   EQ
           customers / \
                  city 'Pune'
```

Now the code can ask precise questions:

- What kind of statement is the root? (`Select`, `Delete`, `Drop`…)
- Does it have a `where` part?
- Which `Table` nodes appear anywhere inside?
- Is there exactly one statement, or did someone sneak in `; DROP TABLE ...`?

The library that does this is **sqlglot**. It understands many SQL dialects. The app always parses with `read="sqlite"`.

## 2.7 LangChain in this project

**LangChain** is a library with building blocks for LLM apps. This project uses only a few pieces:

| Piece | What it is | Used for |
|---|---|---|
| `ChatGroq` | A client for Groq chat models | Talking to the LLM |
| `ChatPromptTemplate` | A prompt with `{placeholders}` | Filling in schema and question |
| `.partial(...)` | Pre-fills some placeholders | Fill schema once, question later |
| The `|` operator | Chains steps: output of one feeds the next | `prompt | model | validator` |
| `RunnableLambda` | Wraps a normal Python function as a chain step | The Pydantic validator |
| `SQLDatabase` | Wraps a database and describes its schema | `get_table_info()`, table names |

`SQLDatabase.get_table_info()` returns the `CREATE TABLE` statements **plus a few sample rows per table** (3 by default). Sample rows help the model see real value formats, for example that `status` is lowercase `'completed'`, or dates look like `2025-06-14`. *This is also why the README warns that sample rows are sent to Groq.*

## 2.8 Streamlit (how the page works)

**Streamlit** turns a Python script into a web app. Its one big rule:

> **Every time the user does anything (clicks, types), Streamlit re-runs the whole script from the top.**

Consequences:

- Normal variables are reset on every click. To remember things, you store them in **`st.session_state`**, a dictionary that survives re-runs for one browser session.
- `st.rerun()` forces an immediate re-run. The project uses it after changing state so the page redraws in its new state.
- Multi-step forms (pick table → pick row → edit → preview → confirm) are built as a **state machine** in `session_state`, for example `update_stage`.

*Why Streamlit:* you build a usable web UI in pure Python quickly, and Streamlit Cloud hosts it for free. *Trade-off:* the re-run model makes complex flows harder, and it is not designed for many concurrent users sharing state.

## 2.9 Parameterized queries (preventing SQL injection)

**SQL injection** happens when user input is pasted into SQL text. If a name field contains `'); DROP TABLE customers; --`, pasting it into SQL could run the `DROP`.

The fix is **parameterized queries**: write `?` placeholders and pass the values separately.

```python
conn.execute('INSERT INTO "customers" ("name") VALUES (?);', ("Asha",))
```

The database treats the value as pure data, never as SQL. All form-based inserts and updates in AskYourDB use this.

Table and column **names** cannot be passed as `?` parameters in SQL. So the project checks names against a strict pattern (`is_valid_identifier`: letters, digits and underscore, not starting with a digit) and wraps them in double quotes.

> **Say it in an interview**
>
> "The LLM only predicts text, so I never trust it. I ground it with the real schema, force strict JSON output validated twice, parse the SQL into an AST with sqlglot to inspect it structurally rather than with string matching, and use parameterized queries for any user-entered values."

# Part 3 — One question, from start to finish

Now we follow a real question through the code. Keep this part open when you read Part 4.

**The question:** *"Which customer has placed the most orders?"*
**Earlier in the chat:** nothing.

### Step 1 — The page starts (`app.py`)

When Streamlit runs `app.py`:

1. `st.set_page_config(...)` sets the tab title, icon and **wide** layout (two side-by-side panels need the width).
2. `conversation_store.init_history_db()` creates the history table if it does not exist yet.
3. The CSS from `ui/styles.py` is injected.
4. `init_session_state()` sets defaults, such as `active_db_name = "ecommerce.db (sample)"`, and loads the last 10 saved exchanges for that database.
5. Three tabs are drawn: **Assistant**, **Schema**, **Upload DB**.

Also, the first time anything imports `core/text_to_sql.py`, module-level code runs once: it reads the API key, connects LangChain's `SQLDatabase` to `data/ecommerce.db`, creates the two `ChatGroq` clients, and builds the SQL chain (prompt + schema + model + validator).

### Step 2 — You type the question (`ui/tabs/assistant_tab.py`)

`st.chat_input` returns your text. The code does **not** answer straight away. It stores the text in `st.session_state.pending_question` and calls `st.rerun()`.

*Why this two-step trick?* On the next run, your question is drawn in the chat immediately, a "Thinking..." spinner shows, and the input box is disabled (`disabled=bool(pending_question)`) so you cannot send a second question while the first is being answered.

On that next run, the code sees `pending_question` and calls `process_question(q)`.

### Step 3 — Routing (`ui/state.py → process_question`)

First, simple keyword checks (no AI):

| Check | Example trigger words | Result |
|---|---|---|
| `is_create_table_request` | "create table", "new table" | Show the create-table form |
| `is_add_column_request` | "add a column", "new column" | Show the add-column form |
| `is_insert_request` | "add a row", "insert data" | Show the insert form |
| `is_update_request` | "update ", "edit ", "change the" | Show the update form |

"Which customer has placed the most orders?" matches none, so it goes to the AI path.

*Why keywords and not the AI for this?* They are instant, free, predictable, and the four actions they route to are exactly the risky ones the author wanted handled by forms. (Weakness in Part 8: a read question containing "update " gets sent to the form.)

### Step 4 — Load history

```python
history_rows = load_recent_history(active_db_name, limit=5)
conversation_history = format_history_for_prompt(history_rows)
```

With no history, this returns the placeholder text `"(no prior questions this session)"`.

### Step 5 — Rewrite the question if it is a follow-up (`rewrite_question`)

If there is no history, the function returns the question unchanged **without calling the AI** (saves time and an API call).

If there were history — say the previous question was "How many orders did Asha place?" and you now ask "What about Ravi?" — the AI would rewrite it to "How many orders did Ravi place?". The reply is structured: `standalone_question` (text) and `was_rewritten` (true/false).

*Why rewrite instead of just pasting the history into the SQL prompt?* It keeps the SQL prompt clean and identical for every question, and the rewritten question can be shown to the user so they can see how the app understood them. If the rewrite call fails for any reason, the original question is used (a **graceful fallback**).

### Step 6 — Generate SQL (`generate_sql`)

```python
result = invoke_structured(sql_chain, {"question": question}, attempts=generation_attempts)
```

`sql_chain` is: prompt (with schema already filled) `|` Groq model with strict JSON schema `|` Pydantic validator.

`invoke_structured` retries **only formatting errors** (broken JSON, wrong field types, Groq's `json_validate_failed`), up to 2 retries, waiting 0.5 s then 1.0 s. Other errors (wrong API key, network) fail immediately, because retrying would not fix them.

Suppose the model returns:

```json
{"sql": "SELECT c.name FROM customers c JOIN orders o ON c.customer_id = o.customer_id GROUP BY c.customer_id ORDER BY COUNT(*) DESC LIMIT 1"}
```

### Step 7 — Clean and check the SQL

In order:

1. `clean_sql`: strip markdown fences if present; first word must be `SELECT`, `WITH`, `INSERT`, `UPDATE` or `DELETE`; add one `;`; must parse as **exactly one** statement.
2. `is_forbidden_structural`: is the AST root `Create`, `Drop`, `Alter` or `TruncateTable`? → blocked.
3. `references_real_schema`: does it mention at least one real table? (Stops nonsense like `SELECT 'Paris'` for "What is the capital of France?")
4. `get_query_type`: `READ`, `INSERT`, `UPDATE`, `DELETE`, or `UNKNOWN` (blocked).

Our query passes and is a `READ`.

### Step 8 — The tie check (`tie_truncation_reason`)

The question contains "most", and does **not** ask for a number ("top 3", "just one"). The SQL's outermost part has a `LIMIT`. So the check fires. The app does **not** run the query. Instead it builds a new question:

```text
Which customer has placed the most orders?

Previous SQL failed a result-completeness check:
SELECT ... LIMIT 1;
Correction required: ... Return all ties: compute RANK() ... filter rank = 1 ...
Do not just remove LIMIT and return all ranks.
```

Back to Step 6. This time the model returns a `RANK()` query. It passes all checks.

*Why "do not just remove LIMIT"?* If the model only deleted `LIMIT 1`, it would return every customer in order — wrong in a different way. The message tells it the correct fix.

### Step 9 — Run the query (`run_query_with_columns`)

The SQL runs on SQLite. Column names come from `cursor.description`, rows from `fetchall()`.

If it had failed (say, a misspelled column), the error message would be added to the question — *"A previous attempt generated this SQL, which failed … Database error: no such column … Please generate a corrected query"* — and the loop would try again. This is **error-feedback self-correction**.

The loop allows `max_retries + 1 = 3` attempts in total.

The function returns a dictionary such as:

```python
{"status": "success", "sql": "...", "columns": ["name"], "rows": [("Jane Doe",)],
 "attempts": 2, "generation_attempts": [...], "correction_errors": [...],
 "rewritten_question": None}
```

### Step 10 — Write the friendly answer

Back in `process_question`, the summarizer model gets the question, SQL and raw rows, and is told: *"Answer in one or two plain, friendly sentences based only on the result. Don't mention SQL."* Because 2 attempts were needed, a note is added: *(needed 2 attempts — corrected a query error along the way)*.

If the summary call fails, a fixed fallback message is used. The user still sees the raw result.

### Step 11 — Show and save

- The question and answer are added to `st.session_state.chat_history` and shown in the left panel.
- The right panel (`_render_latest_result`) shows the SQL with coloured keywords and a dark results table.
- `save_exchange(...)` writes question, SQL and summary into `conversation_history.db`, tagged with the database name. The next question can now use this as history.

### What if the AI had written a DELETE?

Say you typed "Remove customer 12". No keyword matched, so the AI wrote `DELETE FROM customers WHERE customer_id = 12`. Then:

1. `get_query_type` → `DELETE`, so `execute_read_with_retry` returns `status: "not_read"` **without running it**.
2. `is_safe_write` checks it has a `WHERE`. If not → *"would affect the ENTIRE table — blocked."*
3. Otherwise it is stored in `pending_write`. The right panel shows a warning, a plain-English description written by the AI (`describe_write`), the SQL (in an expander), and **Confirm** / **Cancel** buttons.
4. Only on **Confirm** does it run, through `get_connection()` with foreign keys on.

> **Say it in an interview**
>
> "A question goes through keyword routing, then follow-up rewriting, then structured SQL generation. The SQL is parsed and checked; reads go through a tie-completeness check and execute with up to three attempts, feeding database errors back to the model; writes stop for confirmation. A second LLM call turns raw rows into a short answer, and the exchange is saved so follow-ups work."

# Part 4 — File by file

For each file: **why it exists**, **what it connects to**, **the important code**, **every value and why it was chosen**, and **likely interview questions**.

**About the "why" for values:** the code comments state some reasons directly. For others, this guide gives the **likely reasoning** based on what the code does. Those are marked *(likely)*. In an interview, say "I chose X because…" only for reasons you agree with; it is fine to say "a reasonable default I would tune with more data".

## 4.1 `app.py` — the entry point

**Why it exists:** Streamlit needs one script to run (`streamlit run app.py`). This file only assembles the page. It contains no logic, which keeps it easy to read.

**Connects to:** `ui/styles.py` (CSS), `ui/state.py` (session defaults), the three tab files, and `core/conversation_store.py` (history table).

| Line / value | What it controls | Why this value |
|---|---|---|
| `page_title="AskYourDB"` | Browser tab text | The product name |
| `page_icon="assets/AYD_logo.png"` | Browser tab icon | Branding |
| `layout="wide"` | Uses full screen width | The Assistant tab has two panels side by side; the default narrow layout would squash them |
| `st.tabs(["Assistant", "Schema", "Upload DB"])` | The three tabs | Ordered by how often you use them: asking is the main task |
| `unsafe_allow_html=True` on the CSS | Lets raw `<style>` through | Streamlit escapes HTML by default; custom CSS needs this. Safe here because the CSS is fixed text written by the developer |

**Interview question:** *"Why is `app.py` so short?"* — It is just composition. Logic lives in `core/` and UI pieces in `ui/`, so each part can be read, tested and changed separately.

## 4.2 `core/text_to_sql.py` — the brain

**Why it exists:** All the AI and database logic in one place, with no page layout. The UI, the tests and the evaluations all import it.

**Connects to:** `core/structured_output.py` (strict JSON + retries), LangChain (`SQLDatabase`, `ChatGroq`, `ChatPromptTemplate`), sqlglot (parsing), `sqlite3` (running SQL). It is imported by `ui/state.py`, `ui/tabs/*.py` and all the tests.

### Module-level setup (runs once on import)

| Value | What it controls | Why this value |
|---|---|---|
| `load_dotenv()` | Reads `.env` into environment variables | Keeps the API key out of the code and out of Git (`.env` is in `.gitignore`) |
| `get_secret()` checks `os.environ`, then `st.secrets` | Where the key comes from | Local runs use `.env`; Streamlit Cloud uses its Secrets panel. One function supports both. Fails loudly with a clear message if neither has it |
| `DB_PATH = "data/ecommerce.db"` | Default database | The bundled sample so the app works the moment it opens |
| `VALID_TYPES` (10 types) | Column types allowed in forms | SQLite's 4 core storage types (`INTEGER`, `TEXT`, `REAL`, `BLOB`) plus common names people expect (`VARCHAR(255)`, `DATE`, `DATETIME`, `BOOLEAN`, `NUMERIC`, `FLOAT`). SQLite accepts them all. A **fixed list (allow-list)** means user text can never inject SQL through the type field |
| `VALID_SQL_STARTS = {SELECT, DELETE, UPDATE, INSERT, WITH}` | First word allowed in AI SQL | Exactly the reads and data writes the app supports. `WITH` is included because CTE queries start with it. Anything else (`DROP`, `PRAGMA`, `ATTACH`) is rejected before parsing |
| `model="qwen/qwen3.8-27b"` | Which LLM | *(likely)* Available on Groq, good at code/SQL, fast, supports strict JSON schema. A mid-size open model is cheap/free; a bigger model might be more accurate but slower and rate-limited |
| `temperature=0` (both clients) | Randomness | SQL needs the single most likely answer; repeatable evaluations; easier debugging |
| Two clients (`llm`, `summarizer_llm`) with the same settings | Separation of jobs | Lets you change the summary model later (e.g. a smaller, cheaper one) without touching SQL generation |

### `get_connection()`

Opens SQLite and runs `PRAGMA foreign_keys = ON`. **Why:** SQLite has foreign key checking **off by default for each new connection**. Every write goes through here so you cannot insert an order for a customer that does not exist.

### The prompts

`SQL_PROMPT_TEMPLATE` — each rule and why:

| Rule | Why |
|---|---|
| "You are a SQLite expert" | SQLite syntax differs (dates use `date()`, `strftime()`, `julianday()`; no `DATEDIFF`) |
| Return only JSON `{"sql": ...}`, no reasoning or markdown | Matches the strict schema; keeps output machine-readable |
| If unanswerable, return `{"sql": ""}` | Gives the model an honest "no" instead of forcing nonsense SQL. The code treats `""` as a polite refusal |
| No arbitrary `LIMIT` unless a count is asked | LLMs love adding `LIMIT 10`, which silently cuts answers |
| Never select all columns | `SELECT *` sends extra data (privacy, tokens) and makes answers harder to read |
| Wrap column names in double quotes | Protects names with spaces or reserved words (`"order"`, `"group"`) |
| Use only columns from the schema | Reduces hallucinated columns |
| `date('now')` for today | Correct SQLite way to get today's date |

`CUSTOM_SUFFIX` — four extra rules, each fixing a mistake seen during development:

1. **Superlatives → `RANK()` and `rank = 1`** — so ties are not hidden.
2. **Plain `LIMIT` only for explicit counts** — "top 5" is fine.
3. **Counting groups that meet a `HAVING` condition → wrap in `SELECT COUNT(*) FROM (...)`** — otherwise the model returns one count per group instead of one number.
4. **Window functions cannot be filtered in the same query's `WHERE`/`HAVING`** — compute in a subquery/CTE first. This is a real SQL rule the model often breaks, causing an error.

`REWRITE_PROMPT_TEMPLATE` asks for a self-contained question and whether it changed. The `{{` and `}}` in the SQL prompt are **escaped braces**: in LangChain templates `{x}` is a placeholder, so a literal `{` must be written `{{`.

### Pydantic models

- `SQLGenerationResult(sql: str)` — one field. The `description` text is included in the JSON schema, so the model reads it as an extra instruction.
- `RewrittenQuestion(standalone_question: str, was_rewritten: bool)` — the boolean lets the UI show "I understood your question as…" only when a rewrite really happened.

### `build_sql_chain(target_db)`

Gets the schema text once, fills `custom_suffix` and `table_info` with `.partial`, then chains prompt `|` structured model. **Why build it once:** the schema does not change between questions, so it avoids rebuilding the prompt each time. It is rebuilt when the database changes (`load_database`, `refresh_schema`).

### `load_database(path)` and `refresh_schema()`

Swap the active database (after an upload or reset) or re-read the schema (after creating a table or adding a column). They update module **globals** `db`, `sql_chain` and `DB_PATH`. See Part 8 for why globals are a weakness with many users.

### `is_valid_sqlite_file(path)`

Tries to open the file and read `sqlite_master` (SQLite's internal list of tables). If that fails, it is not a valid SQLite database. **Why:** `sqlite3.connect` on a random file does not fail until you query it.

### `clean_sql(sql_text)`

1. Empty → `None`.
2. Remove ```` ```sql ```` fences (models add them even when told not to).
3. First word must be in `VALID_SQL_STARTS`.
4. `strip(";") + ";"` — exactly one trailing semicolon, for consistency.
5. Must parse as exactly one statement.

### `parse_sql_statement(sql)`

`sqlglot.parse(sql, read="sqlite")` returns a list of statements. Returns the statement only if there is **exactly one**. **Why:** `SELECT 1; DELETE FROM customers;` is a classic **stacked query injection**. Rejecting multi-statement input closes it.

### `references_real_schema(query, target_db)`

Collects every `exp.Table` node in the AST and checks at least one is a real table (case-insensitive). **Why:** stops the model answering off-topic questions with made-up SQL like `SELECT 'Paris' AS capital`, which would "succeed" but is meaningless.

### `get_query_type(sql)`

Checks the AST root class: `exp.Delete`, `exp.Update`, `exp.Insert`, or `exp.Query` (which covers `SELECT`, `WITH … SELECT`, and `UNION`). Anything else is `UNKNOWN` and blocked. **Why AST, not first word?** `WITH x AS (...) DELETE ...` starts with `WITH` but is a delete. The AST tells the truth.

### `has_where_clause`, `is_forbidden_structural`, `is_safe_write`

- `has_where_clause`: is the statement's `where` argument present?
- `is_forbidden_structural`: root is `Create`, `Drop`, `Alter` or `TruncateTable`. (Note: `clean_sql` already rejects these by first word. This second check is **defense in depth** in case the first one changes.)
- `is_safe_write`: `UPDATE`/`DELETE` without `WHERE` → blocked, because it would affect every row.

### `describe_write(sql, query_type)`

Asks the summarizer for one plain sentence describing the change, mentioning the actual conditions. **Why:** many users cannot read SQL. Confirming "Delete the customer whose id is 12" is meaningful; confirming raw SQL is not. Falls back to a generic sentence if the AI call fails.

### `rewrite_question(question, conversation_history)`

Skips the AI when there is no history. Builds a chain with the `RewrittenQuestion` schema. Any exception → return the original question. **Why fail open here?** A failed rewrite should not stop the user getting an answer; the worst case is that a vague follow-up is misunderstood.

### `generate_sql(question, generation_attempts)`

Returns a 3-tuple `(sql, query_type, block_reason)`. The different refusal messages matter, because the evaluation counts some of them as *correct* rejections of off-topic questions:

| Situation | Message |
|---|---|
| AI/API call raised an error | `LLM call failed: ...` |
| Empty result object | `Model did not return SQL.` |
| `sql == ""` (honest refusal) or SQL that fails cleaning | `Model declined to generate valid SQL for this question.` |
| Structural change | `That would alter the database structure — not allowed.` |
| No real table | `Generated query didn't reference real data — blocked.` |
| Unknown type | `Generated query type is not allowed.` |

### `tie_truncation_reason(question, sql)`

1. Does the question contain a superlative word? List: `most, least, highest, lowest, best, worst, top, bottom, cheapest, priciest`. *Why these:* the common English ways to ask for an extreme.
2. Does the question ask for a specific count? Four regex patterns catch "top 3", "show me just one", "only five", "limit results to 1". Numbers can be digits or the words one to ten, or "single". *Why words too:* people write "top three" as often as "top 3".
3. Is there a `LIMIT` on the **outermost** query? A `LIMIT` inside a subquery (`WHERE price = (SELECT ... LIMIT 1)`) is fine, because comparing to the maximum still keeps ties.

Only if 1 is yes, 2 is no, and 3 is yes does it return a correction message.

A subtle detail tested in `test_unrelated_number_does_not_authorize_truncation`: *"Which books published in 2026 were borrowed the most?"* contains a number, but 2026 is a year, not a count, so the check still fires.

### `execute_read_with_retry(question, conversation_history="", max_retries=2)`

The main loop (see Part 3 for the walk-through).

| Value | Why |
|---|---|
| `max_retries=2` → 3 attempts | One attempt is often not enough; most fixable errors are fixed by the second try. Beyond three, success rarely improves while cost, latency and rate-limit use grow. *(likely)* A common, sensible default |
| Tie correction **replaces** the question; execution error **appends** to it | For ties the original question plus one correction is enough. For execution errors, keeping the earlier errors in the text lets the model avoid repeating a past mistake |
| Records `generation_attempts` and `correction_errors` | Transparency for the UI and the evaluation reports (e.g. "format retry recovery") |
| `print(...)` on failures | Simple server-side log for debugging |

**Statuses returned:** `success`, `blocked`, `not_read` (a write that needs confirmation), `failed` (all attempts used up).

### Intent detection functions

`is_create_table_request`, `is_insert_request`, `is_update_request`, `is_add_column_request` — lowercase the text and look for trigger phrases. Note the trailing spaces in `"update "`, `"edit "`, `"modify "`: they avoid matching words like `updated` or `editor`.

### Form helpers

| Function | What it does | Key safety choice |
|---|---|---|
| `is_valid_identifier` | Regex `[A-Za-z_][A-Za-z0-9_]*` | Names cannot carry quotes, spaces or `;`, so they cannot break out of `"..."` |
| `cast_value_for_column` | Turns form text into `int`/`float`/`str` based on declared type; `""` → `None` (NULL) | Numbers are stored as numbers, so `price > 100` comparisons work. Bad numbers give a clear error |
| `build_create_table_sql` | Builds `CREATE TABLE` from form columns, with optional PK and FK | Every name validated; type from allow-list |
| `build_insert_sql_and_params` | Returns real SQL with `?` placeholders, the values tuple, and a **preview** string | Executed SQL is parameterized; the preview is only for showing the user |
| `build_update_sql_and_params` | `UPDATE ... SET ... WHERE "pk" = ?` | Always has a `WHERE` on the primary key, so only one row can change. Raises if no fields changed |
| `build_add_column_sql` | `ALTER TABLE ... ADD COLUMN` only | Rename/drop/type change are not offered: they can break existing data or queries |
| `execute_*` | Run through `get_connection()` and commit | Foreign keys enforced. `execute_add_column` also refreshes the schema so the AI sees the new column |

### Schema helpers

| Function | Notes and values |
|---|---|
| `get_schema_details()` | Reads `sqlite_master` (skips internal `sqlite_%` tables), then `PRAGMA table_info` and `PRAGMA foreign_key_list` for each table. Returns `{table: {"columns": [(name, type, is_pk)], "foreign_keys": [(from, to_table, to_col)]}}` |
| `get_primary_key_column()` | First PK column, or `None`. Tables with no PK can't use the update form: without a unique key you cannot safely target a single row |
| `get_foreign_key_map()` | `{column: (ref_table, ref_column)}` — tells the forms which fields need dropdowns |
| `get_column_values_for_dropdown(limit=200)` | Real values for FK dropdowns, so you cannot pick a parent row that does not exist. **200** *(likely)*: enough for demo tables, small enough that the dropdown stays usable and fast |
| `get_table_rows(limit=200)` | Rows for the update form's row picker. Same reasoning for 200 |
| `get_row_by_pk()` | Fetches the current row so the edit form is pre-filled. Uses a `?` parameter |

### `run_query_with_columns(sql)` and `ask_question()`

`run_query_with_columns` runs SQL and returns column names and rows, always closing the connection (`try/finally`). `ask_question` is a headless helper for scripts: it runs the whole pipeline and prints the SQL.

**Interview questions on this file:**

- *Why parse SQL instead of using regex?* — Regex cannot understand nesting, comments, or `WITH ... DELETE`. An AST gives the true statement type and structure.
- *What happens if the model writes `SELECT * FROM customers; DROP TABLE customers`?* — It parses as two statements, so `parse_sql_statement` returns `None`, `clean_sql` returns `None`, and it is blocked. Tested in `test_multiple_statements_and_structural_sql_remain_blocked`.
- *Why is `max_retries` 2?* — Three total attempts balances accuracy against latency, cost and rate limits; most fixable errors are fixed by attempt two.

## 4.3 `core/structured_output.py` — strict JSON and format retries

**Why it exists:** Getting reliable, typed output from an LLM is a separate concern from SQL. Keeping it separate means the same code serves both the SQL schema and the rewrite schema, and it can be unit-tested with a fake model.

**Connects to:** used by `text_to_sql.py`; its constants are recorded by `tests/eval_set.py`.

### `build_structured_model(llm, schema)`

1. `schema.model_json_schema()` — Pydantic produces the JSON Schema.
2. `definition["additionalProperties"] = False` — the reply may not contain extra keys. **Why:** strict mode at the provider requires it, and it stops the model adding a `"reasoning"` field.
3. `llm.bind(response_format={"type": "json_schema", "json_schema": {"name": ..., "strict": True, "schema": ...}})` — attaches the schema to every call.
4. A `validate` step: `json.loads(message.content)` then `schema.model_validate(..., strict=True)`.

The module docstring says **"without tool calling"**. Tool/function calling is another way to get structured data, but it adds an extra layer and failure mode (`tool_use_failed`). Using `response_format` directly is simpler.

### `is_format_error(error)` — what counts as retryable

- `json.JSONDecodeError` (not valid JSON) or Pydantic `ValidationError` (wrong shape/type) → yes.
- An API error whose body has code `tool_use_failed` or `json_validate_failed` (Groq's format failures) → yes.
- Everything else (bad API key, network failure, rate limit) → **no**.

**Why not retry everything?** A wrong API key will fail every time. Retrying just wastes time and hides the real problem. The docstring says this: *"authentication/configuration failures fail immediately"*.

### `invoke_structured(chain, inputs, attempts=None, max_retries=FORMAT_RETRIES)`

| Value | Why |
|---|---|
| `FORMAT_RETRIES = 2` (3 tries total) | Format errors are usually random one-off glitches; a second try almost always works. More tries add delay for little gain |
| Wait `0.5 * (index + 1)` → 0.5 s, then 1.0 s | A short **linear backoff**: gives the provider a moment without making the user wait long. Exponential backoff matters more for rate limits, which are not retried here |
| `OUTPUT_METHOD = "json_schema_strict"` | A label written into evaluation reports, so results can be tied to the output method used |
| `attempts` list | Records `success` / `format_error` / `error` for each try, so the evaluation can measure "format retry recovery" |

**Worst-case number of AI calls for one question:** rewrite (up to 3) + SQL generation (3 query attempts × up to 3 format tries = 9) + summary (1) = **13**. Typical is 2–3. This is why rate limits and the evaluation `--delay` matter.

## 4.4 `core/conversation_store.py` — chat memory

**Why it exists:** Streamlit's `session_state` is lost when the page is refreshed. Saving exchanges to a small SQLite file keeps history across refreshes and restarts, and gives follow-up questions their context.

**Connects to:** `app.py` (creates the table), `ui/state.py` (load/save), `assistant_tab.py` (save, clear).

| Value | Why |
|---|---|
| `HISTORY_DB_PATH = "conversation_history.db"` | Separate file from the user's data: the app never mixes its own records into a database being analysed. Listed in `.gitignore` so personal history is not committed |
| Table columns `id, timestamp, db_name, question, sql, summary` | `db_name` scopes history to one database (switching databases does not mix conversations); `timestamp` for auditing; no raw results stored (smaller and less sensitive) |
| `load_recent_history(limit=5)` (default, used for the prompt) | Enough context for follow-ups ("those", "the same but for Pune") while keeping the prompt short. Older turns rarely matter and add tokens and confusion |
| `limit=10` (used in `ui/state.py` for display) | Show a little more for the user to read than the model needs |
| `ORDER BY id DESC LIMIT ?` then `reversed` | Fetch the newest N, then put them oldest-first so they read like a conversation |
| `"(no prior questions this session)"` | A fixed placeholder that `rewrite_question` recognises to skip the AI call |
| Parameterized `?` everywhere | Questions are user text; this prevents injection into the history table |

## 4.5 `ui/state.py` — session memory and the router

**Why it exists:** Holds everything about the current browser session and decides where each question goes. Separating it from the tab layout keeps `assistant_tab.py` focused on drawing.

| Value | Why |
|---|---|
| `PANEL_HEIGHT = 460` (pixels) | Fixed-height scrolling panels keep chat and results side by side without the page growing. 460 px fits a typical laptop screen under the title and tabs *(likely)* |
| `blank_column()` defaults: `type "TEXT"`, `is_pk False`, no FK | TEXT is the safest default type (accepts anything); most columns are not keys |
| `active_db_name = "ecommerce.db (sample)"` | The "(sample)" label keeps its history separate from an uploaded file that happens to be named `ecommerce.db` |
| `update_stage = "pick_table"` | First stage of the update state machine: `pick_table → pick_row → edit → preview` |

- `init_session_state()` — sets every key only **if missing**, because it runs on every re-run.
- `switch_database()` — resets all pending forms and loads the new database's history, so a half-finished form for the old database can't be submitted against the new one.
- `process_question()` — the router (Part 3, steps 3–10). Returns one dictionary with `question, sql, result, columns, summary`. Form requests return `sql: "(form)"`.

## 4.6 `ui/tabs/assistant_tab.py` — the main screen

**Why it exists:** Draws the chat panel (left) and the "inspector" panel (right), and holds all the forms.

**The right panel picks what to show by priority:**

```text
add-column form > insert form > update form > create-table form
  > write confirmation > latest result > "Ask a question…" hint
```

Only one thing shows at a time, so the user is never confused about what they are confirming.

**Patterns to know:**

- **Preview → confirm** for every change. The SQL is shown with `st.code` before anything runs.
- **FK-aware inputs** (`_fk_aware_input`): foreign-key columns become dropdowns of real values, so invalid references cannot be typed.
- **Unchanged fields are skipped** in updates: only real changes go into `SET`.
- **Primary key cannot be edited** in the update form, because changing a key can break the rows that point to it.
- **Empty PK on insert** — "leave blank to auto-assign": SQLite auto-assigns an `INTEGER PRIMARY KEY`.
- Unique `key=` on every widget — Streamlit needs unique keys when several similar widgets exist.
- The chat input placeholder says "your store's data" — written for the e-commerce sample.
- `describe_write` is called inside `_render_write_confirmation`, so it runs on every re-run while the panel is open (see Part 8).
- **Security note:** `render_dark_table` and `highlight_sql` HTML-escape all values, so data like `<script>` in a database cell is shown as text, not run. This prevents **cross-site scripting (XSS)**.

## 4.7 `ui/tabs/schema_tab.py` and `ui/tabs/upload_tab.py`

**Schema tab:** shows each table as a card, two per row, with columns, types, a key icon for primary keys and the relationships. *Why:* users need to know what they can ask about. Two per row fits the wide layout.

**Upload tab:**

| Value | Why |
|---|---|
| `MAX_UPLOAD_MB = 50` | Big enough for realistic demo databases; small enough to protect a free hosting instance's memory and disk. (Streamlit's own default limit is 200 MB.) |
| Accepted types `db, sqlite, sqlite3` | The common SQLite file extensions |
| `tempfile.NamedTemporaryFile(delete=False, suffix=".db")` | Saves the upload to a real file path that SQLite can open. `delete=False` keeps it after the `with` block; the code deletes the *previous* temp file itself when you load another or reset |
| Validity check before switching | A bad file is deleted and an error shown; the current database is untouched |
| Privacy caption | Honest notice that schema and results are sent to Groq |

## 4.8 `ui/sql_render.py` and `ui/styles.py`, `.streamlit/config.toml`

- `highlight_sql` — one regex finds strings, quoted identifiers, numbers and keywords, and wraps each in a coloured `<span>`. Everything is HTML-escaped. Colours match the VS Code "Dark+" theme, so it looks familiar to developers.
- `styles.py` — fonts (Space Grotesk for headings, IBM Plex Sans/Mono for text and code), colour variables, fixed panel styling, and a sticky "query.sql" tab bar with three window dots to look like a code editor.
- `config.toml` — Streamlit's dark theme. `primaryColor = "#0B6E76"` (teal) is the brand colour, reused for the chat header and send button.

## 4.9 `scripts/` — building the sample databases

**`create_schema.py`** — drops and recreates the four e-commerce tables. Note that `order_items.unit_price` is stored separately from `products.price`. **Why:** in real shops prices change; an order must remember the price **at the time of purchase**. This also makes questions like "revenue using recorded item prices" meaningful.

**`generate_data.py`** — fills the tables with fake data using **Faker**.

| Value | Why |
|---|---|
| `random.seed(42)` and `Faker.seed(42)` | **Reproducibility:** the same "random" data every time, so reference answers stay valid. 42 is a conventional arbitrary seed |
| 50 customers, 30 products, 150 orders, 1–4 items each (423 items in the shipped file) | Small enough to check answers by hand, large enough for joins, groups, ties and some customers with no orders |
| 5 categories | Enough for "by category" questions with meaningful differences |
| statuses `completed / pending / cancelled` | Enables filter questions ("completed revenue", "% cancelled"). Shipped file: 58 / 52 / 40 |
| signups up to 2 years back, orders up to 1 year back, end `2026-01-01` | Realistic time spread for monthly and date questions |
| price `uniform(5, 500)`, rounded to 2 decimals | Realistic money values |

**`create_library_demo.py`** — builds `library_demo.db` (authors, books, members, loans) with hand-picked data. It **refuses to overwrite** an existing file, uses `CHECK` constraints (due date ≥ borrowed date), and finishes with `PRAGMA integrity_check` and `PRAGMA foreign_key_check`. **Why hand-picked:** the data was designed to contain specific test situations — a two-way tie for most-borrowed book, unreturned and overdue loans, a late return, members who never borrowed.

## 4.10 `requirements.txt`

| Pin | Why |
|---|---|
| `streamlit>=1.37.0` | Needs newer features like `st.container(key=..., height=...)` used for the panels |
| `langchain==0.1.17`, `langchain-core==0.1.52`, `langchain-community==0.0.36`, `langchain-groq==0.1.3` | LangChain changes its APIs often; exact pins keep these versions working together |
| `sqlglot==30.17.0` | The safety code depends on the exact AST class names; a new version could change them |
| `pydantic>=2,<3` | Code uses Pydantic v2 methods (`model_json_schema`, `model_validate`) |
| `pandas`, `python-dotenv`, `Faker` | Results table, `.env` loading, sample data |

# Part 5 — The safety design, in one place

An interviewer will often ask: *"You let an AI write SQL against a database. How do you stop it doing damage?"* Answer with these **layers**. Each one catches what the previous might miss.

| # | Layer | Where | Stops |
|---|---|---|---|
| 1 | Keyword routing to forms | `ui/state.py` | AI inventing values for inserts/updates/table creation |
| 2 | Strict JSON schema + local Pydantic check | `structured_output.py` | Unparseable or extra output |
| 3 | First-word allow-list | `clean_sql` | `DROP`, `PRAGMA`, `ATTACH`, anything unexpected |
| 4 | Exactly one statement | `parse_sql_statement` | Stacked queries (`...; DROP TABLE ...`) |
| 5 | Structural statement check on the AST | `is_forbidden_structural` | `CREATE`/`DROP`/`ALTER`/`TRUNCATE` (second line of defense) |
| 6 | Must use a real table | `references_real_schema` | Made-up answers to off-topic questions |
| 7 | Statement type from AST | `get_query_type` | Writes disguised as reads (`WITH ... DELETE`) |
| 8 | Writes never auto-run | `execute_read_with_retry` | Accidental changes |
| 9 | `UPDATE`/`DELETE` need `WHERE` | `is_safe_write` | Whole-table changes |
| 10 | Human confirmation + plain-English description | `assistant_tab.py` | Changes the user did not intend |
| 11 | Foreign keys enforced on writes | `get_connection` | Broken relationships |
| 12 | Parameterized values, validated names | form builders | SQL injection through forms |
| 13 | HTML escaping | `sql_render.py` | XSS from database contents |
| 14 | Tie-completeness check | `tie_truncation_reason` | Correct-looking but incomplete answers |

**Honest gaps** (good to mention yourself): reads run on a normal read-write connection, not a read-only one; an `UPDATE` with a too-broad `WHERE` (e.g. `WHERE 1=1`) passes the `WHERE` check and relies on the human confirming; there is no query timeout. See Part 8.

> **Say it in an interview**
>
> "I use defense in depth: structured output, an allow-list, single-statement parsing, AST-based classification, no auto-run for writes, mandatory WHERE, human confirmation with a plain-English description, and parameterized forms. The biggest next step would be running reads on a read-only connection, which my evaluation harness already does."


# Part 6 — Testing and evaluation

There are three kinds of tests. Know the difference.

| Kind | Files | Calls the AI? | Purpose |
|---|---|---|---|
| **Unit tests** | `test_structured_output.py`, `test_sql_pipeline.py`, `test_eval_scoring.py`, `test_library_holdout.py` | **No** (the model is replaced with a fake, called **mocking**) | Prove the code logic is right; fast, free, repeatable |
| **Accuracy evaluations** | `eval_set.py` (+ `check_ground_truth.py`), `eval_library_holdout.py` (+ `library_holdout.py`) | Yes | Measure how often the app gets the right answer |
| **Browser smoke test** | `browser_upload_smoke.py` | Yes | Drive the real web app with Playwright: upload the library DB, ask 5 questions, check answers |

## 6.1 Unit tests — what each proves

**`test_structured_output.py`**

- The provider gets `type: json_schema`, `strict: True`, and `additionalProperties: False`.
- `{"sql": 123}` is rejected (strict typing).
- A JSON error is retried and recorded as `format_error` then `success`.
- Retries stop after 3 tries.
- A configuration error (`invalid API key`) is **not** retried (exactly 1 call).
- Groq's `json_validate_failed` code is retried.

**`test_sql_pipeline.py`** — uses `patch.dict(os.environ, {"GROQ_API_KEY": "test-key"})` so importing the module needs no real key, and patches the chain so no network call happens.

- A recovered format error is visible in the outcome.
- A generated `DELETE` returns `not_read` and is **never executed**.
- Multi-statement SQL and `DROP TABLE` are blocked and never executed.
- An empty `sql` gives the "declined" message.
- A tie: first answer uses `LIMIT 1`, the check fires, the second answer uses `RANK()`, and both tied books are returned. Execution happens **only once** (the bad SQL is never run).
- A persistent tie error stops after exactly 3 model calls with status `failed`.
- "top 3", "top three", "just one", "Limit to 1", "the first book", and nested `LIMIT` are all allowed.
- A year (2026) does not count as a requested result count.

**`test_eval_scoring.py`** — tests the scorer itself (if the scorer is wrong, every accuracy number is wrong):

- Row associations matter: `[(1,'A'),(2,'B')]` ≠ `[(1,'B'),(2,'A')]`.
- Duplicates matter.
- Row order is ignored unless the question needs order.
- Numbers within ±0.005 match; `'10'` (text) does not equal `10`.
- `None` ≠ `0`; different column counts never match.
- Matching is **not greedy** (explained below).

**`test_library_holdout.py`** — checks the 20 reference SQL answers against answers **computed independently in plain Python**. If a reference SQL had a bug, this would catch it. This is "testing the test".

## 6.2 How an answer is scored (`results_match`)

The app's rows are compared to the reference rows:

1. Same number of rows, or it fails.
2. Each cell: numbers match within **absolute tolerance 0.005001**; anything else must be the **same type and value**.
3. Unordered by default; ordered only when the question asks for order (e.g. by month).
4. Unordered matching uses **bipartite matching** (an augmenting-path algorithm). Each actual row must pair with a different expected row.

**Why tolerance 0.005001?** Money is rounded to 2 decimals. Half a cent (0.005) is the largest difference caused only by rounding. The extra `0.000001` absorbs floating-point error, because computers cannot store 0.005 exactly. Any bigger difference is a real error.

**Why same type?** `'10'` and `10` look the same on screen but mean the model treated a number as text — a real bug.

**Why not greedy matching?** With tolerance, a row can match more than one expected row. A greedy approach might pair rows badly and report a false failure. Example from the tests: actual `[0.004, 0]` vs expected `[0, 0.008]`. Greedy could pair `0.004 → 0`, leaving `0` vs `0.008` (fail). Proper matching pairs `0.004 → 0.008` and `0 → 0` (pass).

## 6.3 The development evaluation (`eval_set.py`) — 30 questions, e-commerce

- Questions range from "How many customers are there?" to window-function questions (running totals, consecutive months, second order within 30 days). One question is in **Hinglish** (Hindi written in Latin letters) to test language robustness.
- Many questions include an **output contract** ("Return only customer names, including ties", "rounded to two decimals"). **Why:** without it, a correct answer with an extra column or different rounding would be scored wrong. The contract makes scoring fair and unambiguous.
- Queries run on a **read-only** connection (`?mode=ro` and `PRAGMA query_only = ON`), so evaluation can never change the database.
- The report records the model, temperature, retry settings, a **SHA-256 hash of the database and of the pipeline code**. **Why:** anyone can verify which exact code and data produced the numbers.
- `--resume` continues an interrupted run, but only if all settings and questions match.
- Two **request-handling checks**: "What is the capital of France?" must be blocked for the right reason (not because of a network error), and "Remove the customer named …" must become a `DELETE` awaiting confirmation that passes `is_safe_write`.

| Value | Why |
|---|---|
| `--delay` default 2.0 s (README recommends 12) | Pause between questions to stay under Groq's free-tier rate limits; 12 s is safer because each question can make several calls |
| `max_retries` 2 | Same as the app, so the evaluation measures the real app |
| `benchmark_version` 4 | The question set changed over time; the version stops comparing results from different sets |

## 6.4 The holdout evaluation (`eval_library_holdout.py`) — 20 new questions, library

A **holdout set** is test data kept aside and **not** used while building the system. It measures how well the system **generalises**.

Why this evaluation is believable:

1. Questions are natural ("Which members have borrowed the most books?"), with no SQL hints or output contracts.
2. Questions, reference SQL and scoring rules were fixed **before** running, and the app's prompts and retry logic were not changed afterward.
3. Expected answers are computed and saved to `frozen_cases.json` (with a hash) **before the first model request**.
4. After the run, the code asserts the pipeline and database hashes have not changed.
5. The reference SQL is checked against independent Python (section 6.1).

Because questions have no output contract, `answer_projection` allows **extra or reordered columns** (it tries every way of picking columns) — but never extra, missing or duplicate rows. **Why:** "Which books…" answered with title **and** author is still right; returning a wrong book is not.

The README is honest that the library schema was used for five demo questions earlier, so it is "new questions", not a "never-seen database".

## 6.5 The results and what they mean

| Metric | E-commerce (30 dev) | Library (20 new) |
|---|---:|---:|
| First-attempt accuracy | 70% | 75% |
| Accuracy after retries | 100% | 85% |
| SQL execution success | 100% | 95% |
| Formatting retry recovery | 9/9 | 2/3 |

How to read them:

- **First-attempt vs after retries:** the retry and tie-correction loop adds a lot (+30 points on development, +10 on holdout).
- **Development vs holdout:** 100% vs 85% after retries. The development set was used while improving prompts, so it is optimistic. The holdout number is the more honest estimate of real performance. This gap is a normal sign of some **overfitting** to the development questions.
- **Execution success ≠ accuracy:** in the holdout, 19/20 queries ran but only 17 were right. One left out genres with zero count (an `INNER JOIN` instead of `LEFT JOIN`); one returned 0 October loans instead of 5 (the README does not record the cause). **SQL that runs can still be wrong.**
- **Small samples:** 20 questions means each question is 5 percentage points. These are single runs on small custom sets, not a benchmark like Spider or BIRD.

> **Say it in an interview**
>
> "I separated unit tests that mock the model from evaluations that call it. The scorer itself is tested — type-strict, half-cent tolerance, bipartite matching, duplicates matter. I kept a 20-question holdout on a different schema, froze answers and hashed code and data before running. Retries took the dev set from 70% to 100%, but the honest number is the holdout: 75% first try, 85% after retries."


# Part 7 — Design choices and alternatives

| Decision | What the project does | Alternatives | Trade-off |
|---|---|---|---|
| LLM provider | Groq, open-weight Qwen model | OpenAI/Anthropic APIs; local model with Ollama | Groq: fast and free tier, but rate limits. Larger hosted models: often more accurate, cost money. Local: private, needs a GPU, slower |
| Prompting | Zero-shot + schema + hand-written rules | **Few-shot** (add solved example questions); **retrieve similar examples** from a bank (RAG) | Few-shot often raises accuracy but makes prompts longer and can overfit to examples |
| Schema in prompt | Whole schema + sample rows every time | **Schema linking**: pick only relevant tables first | Whole schema is simple and fine for small DBs; for hundreds of tables it would not fit or would confuse the model |
| Output format | Strict JSON schema | Plain text + regex; tool/function calling | JSON schema is the most reliable to parse; tool calling adds another failure mode |
| Safety analysis | sqlglot AST | Regex/keyword checks; database permissions | AST is far more accurate than regex. **Database-level read-only users** would be stronger still (enforced by the database, not the app) |
| Error handling | Retry with error message fed back | Single attempt; generate several candidates and vote (**self-consistency**) | Retry is cheap and effective; voting costs several times more calls |
| Follow-ups | Separate rewrite step | Put chat history straight into the SQL prompt | Rewrite keeps the SQL prompt stable and makes the interpretation visible; costs an extra call |
| Intent detection | Keywords | Ask an LLM to classify intent | Keywords are instant and predictable but miss phrasings and can mis-route |
| Writes | AI writes for update/delete with confirmation; forms for create/insert/update/add column | Disable writes entirely | Read-only would be safest; the project shows a controlled way to allow changes |
| History storage | Local SQLite file | Database server; in-memory only | SQLite is simple; it is not per-user |
| UI | Streamlit | React + FastAPI backend | Streamlit is quick for Python developers; a custom frontend scales better and supports many users |
| Framework | Small parts of LangChain | Call the Groq SDK directly | LangChain gives prompt templates and chaining, but pinned old versions and extra dependencies |

**What is essential vs an implementation choice?**

- *Essential to the idea:* schema grounding, an LLM that writes SQL, executing on the database, checking SQL before running it.
- *Implementation choices:* Groq, Qwen, LangChain, Streamlit, SQLite, the exact retry counts, the keyword lists, the colour theme.

# Part 8 — Known weaknesses (and how you would fix them)

Talking about weaknesses honestly is a strength in interviews. Each item says *what*, *why it matters*, and *a fix*.

1. **Shared global database state.** `load_database()` changes module-level globals (`db`, `sql_chain`, `DB_PATH`). Streamlit runs all users in one Python process, so if user A uploads a file, user B's questions may run against it. *Fix:* keep the database path and chain in `st.session_state` per user. (The README already says uploads are for local or single-user use.)
2. **History is not per user.** `conversation_history.db` is keyed by database name only. Two users on the sample database share history. *Fix:* add a session or user id column.
3. **Reads use a read-write connection.** `run_query_with_columns` relies on the classification being right. *Fix:* open reads with `?mode=ro` and `PRAGMA query_only = ON`, as the evaluation already does.
4. **No query timeout or row cap.** A huge cross join could hang the app or return millions of rows. *Fix:* SQLite progress handler to cancel long queries; fetch at most N rows for display.
5. **Keyword routing can mis-route.** "Which orders had a status **update** last week?" contains `update ` and opens the update form. *Fix:* only route when the phrase is at the start, or use a small LLM intent classifier with keywords as a fallback.
6. **Broad `WHERE` passes.** `DELETE FROM orders WHERE 1=1` has a `WHERE` and passes `is_safe_write`. The human confirmation is the last guard. *Fix:* run a `SELECT COUNT(*)` with the same `WHERE` first and show "This will delete 150 rows".
7. **`describe_write` runs on every re-run** of the confirmation panel, causing repeated API calls. *Fix:* compute it once when the write is created and store it in `pending_write`.
8. **Data sent to a third party.** Schema, sample rows and query results (for the summary) go to Groq. *Fix:* a local model for sensitive data, or summarise only small/aggregated results.
9. **Schema tab inserts table and column names into HTML without escaping.** An uploaded database with a table named like an HTML tag could inject markup. *Fix:* `html.escape` the names, as `sql_render.py` already does for values.
10. **Large schemas.** Sending the full schema every time does not scale to hundreds of tables. *Fix:* schema linking / retrieval of relevant tables.
11. **Evaluation size.** 30 + 20 questions, single runs, one model. *Fix:* a larger set, repeated runs to measure variance, or a public benchmark subset (Spider, BIRD).
12. **Old LangChain pins** (0.1.x). *Fix:* upgrade, or call the Groq SDK directly since only a few features are used.


# Part 9 — Interview preparation

## 9.1 The 60-second pitch

> "AskYourDB is a Text-to-SQL assistant built with Streamlit, LangChain and an open-weight model on Groq. You ask a question in English; the app grounds the model in the real schema, gets SQL back as strict JSON, and parses it with sqlglot before anything runs. Structural changes and multi-statement SQL are blocked, writes need confirmation and a WHERE clause, and inserts and updates go through parameterized forms. Reads retry with the database error fed back, and a check catches LIMIT hiding tied answers. Follow-ups are rewritten into standalone questions from saved history. I evaluated it on 30 development questions and a frozen 20-question holdout on a different database: 75% first try and 85% after retries on the holdout."

## 9.2 Question bank with model answers

**Architecture**

1. *Walk me through what happens when I ask a question.* → Part 3, in about six steps: route, rewrite, generate, check, execute with retry, summarise and save.
2. *Why split `core/` and `ui/`?* → Logic can be unit-tested without a browser and reused by the evaluation scripts; the UI can change without touching logic.
3. *Why a separate history database?* → Never write app data into the user's database; history survives page refreshes; scoped per database.
4. *How do follow-up questions work?* → Last 5 exchanges are formatted and an LLM rewrites the question into a standalone one with a structured `was_rewritten` flag; on failure it falls back to the original.

**LLM and prompting**

5. *Why temperature 0?* → SQL needs the most likely, consistent answer; repeatable evaluation and debugging.
6. *What is schema grounding and why needed?* → The model has never seen your database; giving it the `CREATE TABLE` statements and sample rows lets it use real names and value formats.
7. *How do you handle hallucinated columns?* → Prompt rule, plus execution error fed back for retry, plus a real-table check.
8. *Why the CUSTOM_SUFFIX rules?* → Each fixes an observed failure: hidden ties, wrong HAVING counts, filtering window functions in the same query.
9. *Zero-shot vs few-shot?* → Zero-shot here; few-shot could improve accuracy at the cost of prompt length and possible overfitting.
10. *Why two LLM clients?* → Different jobs (SQL vs summary); can swap the summary model independently.

**Structured output**

11. *What is structured output and why use it?* → Constrains the reply to a JSON schema so SQL can be extracted reliably.
12. *Why validate locally if Groq already enforces the schema?* → Defense in depth; never trust an external service fully.
13. *Which errors are retried?* → Only format errors (JSON decode, Pydantic validation, Groq `json_validate_failed`/`tool_use_failed`). Auth/config errors fail fast because retrying cannot fix them.
14. *Why `additionalProperties: false`?* → Required for strict mode, and stops extra fields.

**Safety**

15. *How do you stop `DROP TABLE`?* → First-word allow-list, AST structural check, and the model never gets to run anything but reads automatically.
16. *What is SQL injection and how do you prevent it?* → User input executed as SQL; prevented with parameterized `?` values and allow-listed, validated identifiers.
17. *Why parse instead of regex?* → AST knows the real statement type and structure (`WITH ... DELETE`, comments, nesting).
18. *Why must UPDATE/DELETE have WHERE?* → Without it every row changes.
19. *What would you add next for safety?* → Read-only connection for reads, row-count preview for writes, query timeouts, database-level permissions.

**The tie check**

20. *Explain the tie problem.* → `ORDER BY ... LIMIT 1` returns one of several equal winners; answer looks right but is incomplete.
21. *How does the check avoid false alarms?* → Only for superlative questions without an explicit count, and only for an outer `LIMIT`; nested `LIMIT` and "top 3" are allowed; years are not counts.
22. *Why not just remove the LIMIT?* → That would return all rows, not the winners.

**Evaluation**

23. *How did you measure accuracy?* → Execution accuracy: compare result rows with reference SQL results.
24. *Why compare results instead of SQL text?* → Many different SQL queries are correct; results are what matter.
25. *Explain your tolerance and type rules.* → Half-cent tolerance for rounding; type-strict so text-numbers count as wrong.
26. *Why bipartite matching?* → Greedy matching can fail falsely with tolerance; matching finds a valid pairing if one exists.
27. *Why is the holdout lower?* → The dev set guided prompt changes, so it is optimistic; the holdout measures generalisation.
28. *How do you know you didn't tune on the holdout?* → Frozen answers, hashes of code/data/questions recorded and asserted unchanged; prompts not changed after.
29. *What is the difference between execution success and accuracy?* → Running without error vs giving the right answer; 19 vs 17 of 20.
30. *Are these numbers reliable?* → Single runs on small custom sets; indicative, not a benchmark.

**Streamlit**

31. *How does Streamlit manage state?* → Script re-runs on every interaction; `st.session_state` persists per session; `st.rerun()` to redraw.
32. *Why the `pending_question` trick?* → Show the question and spinner immediately and disable input while processing.
33. *How do multi-step forms work?* → A small state machine (`update_stage`) in session state.

**Data and SQL**

34. *Why store `unit_price` in `order_items`?* → Price at time of purchase; product prices can change.
35. *Why turn on foreign keys?* → SQLite has them off per connection by default.
36. *Why seed the data generator?* → Reproducible data, so reference answers stay valid.

**Judgement**

37. *What would you change to support many users?* → Per-session database state, per-user history, a proper backend, read-only DB users, caching, rate limiting.
38. *What would you change to support large databases?* → Schema linking, table/column descriptions, few-shot retrieval, row limits and timeouts.
39. *What was the hardest bug?* → A good honest answer: the tie problem — SQL ran and looked right but was incomplete, which taught that execution success is not correctness.
40. *If you had another week?* → Read-only execution, write row-count preview, larger holdout with repeated runs, few-shot retrieval experiment.

## 9.3 Practice method

1. Explain Part 1.4's diagram out loud from memory.
2. Trace Part 3 for a new question of your own, naming each function.
3. Pick five values from the reference table below and justify each in one sentence.
4. Answer ten random questions from 9.2 without looking.


# Reference — every configured value and why

| Value | Where | What it controls | Why this value | If you changed it |
|---|---|---|---|---|
| `temperature=0` | `text_to_sql.py` | LLM randomness | Deterministic, repeatable SQL | Higher: varied, usually less accurate answers |
| `model="qwen/qwen3.8-27b"` | `text_to_sql.py` | Which LLM | *(likely)* Good at code, fast and free on Groq, supports strict JSON | Bigger model: maybe more accurate, slower/costlier. Smaller: faster, less accurate |
| `max_retries=2` | `execute_read_with_retry` | Query attempts (3 total) | Most fixable errors fixed by 2nd try; limits cost/latency | Lower: less recovery. Higher: more calls, little gain |
| `FORMAT_RETRIES=2` | `structured_output.py` | Format attempts (3 total) | Format glitches are random; one retry usually enough | 0: transient glitches become failures |
| Backoff `0.5*(i+1)` s | `invoke_structured` | Wait between format retries | Short pause without making the user wait | Longer: slower UI; none: may hit same glitch |
| `additionalProperties=False` | `build_structured_model` | Extra JSON keys | Required for strict mode; no extra fields | Model could add unexpected keys |
| `strict=True` (provider and Pydantic) | `structured_output.py` | Exact schema/type matching | Defense in depth | Wrong types could slip through |
| `VALID_SQL_STARTS` | `text_to_sql.py` | Allowed first words | Only supported reads/writes | Adding words widens attack surface |
| `VALID_TYPES` (10) | `text_to_sql.py` | Form column types | SQLite core types + familiar names; allow-list | Free text type would allow injection |
| Superlative word list | `tie_truncation_reason` | When the tie check applies | Common words for extremes | Missing words: ties hidden; extra: false alarms |
| Number words one–ten + "single" | `tie_truncation_reason` | What counts as an explicit count | People write "top three" | Fewer: false tie alarms |
| `limit=5` history for prompt | `conversation_store.py` | Context for rewrites | Enough for follow-ups, short prompt | More: longer prompt, more confusion |
| `limit=10` history for display | `ui/state.py` | Chat shown on load | User sees a bit more than the model | Purely display |
| `"(no prior questions this session)"` | `conversation_store.py` | No-history marker | Lets rewrite skip the AI call | Must match `rewrite_question` exactly |
| `HISTORY_DB_PATH` separate file | `conversation_store.py` | Where history lives | Never write into user's data; git-ignored | — |
| `DB_PATH="data/ecommerce.db"` | `text_to_sql.py` | Startup database | Works immediately with sample data | — |
| `PRAGMA foreign_keys = ON` | `get_connection` | FK enforcement | Off by default in SQLite | Off: orphan rows possible |
| `limit=200` dropdown/rows | `text_to_sql.py` | Rows loaded for forms | *(likely)* Enough for demo tables, keeps UI fast | Higher: slow/huge dropdowns |
| `PANEL_HEIGHT=460` | `ui/state.py` | Panel height (px) | *(likely)* Fits a laptop screen with side-by-side panels | — |
| `layout="wide"` | `app.py` | Page width | Two panels side by side | Narrow: squashed panels |
| `MAX_UPLOAD_MB=50` | `upload_tab.py` | Upload size | Realistic demos, protects free hosting | Larger: memory/disk risk |
| `delete=False` temp file | `upload_tab.py` | Temp file lifetime | SQLite needs a lasting path; old file deleted manually | True: file gone before use |
| `"ecommerce.db (sample)"` | `ui/state.py` | History key for sample | Separate from an uploaded file with the same name | — |
| `seed(42)` | `generate_data.py` | Random data | Reproducible data and answers | No seed: answers change each rebuild |
| 50 / 30 / 150 / 1–4 | `generate_data.py` | Data size | Small enough to verify, big enough for joins/ties | — |
| Tolerance `0.005001` | `eval_set.py` | Numeric match | Half a cent + float error | Bigger: wrong answers pass; smaller: rounding fails |
| `ordered` flag | `eval_set.py` | Row order matters? | Only when the question needs order | Always ordered: unfair failures |
| `--delay 12` (README) | evals | Seconds between questions | Stay under free-tier rate limits | Lower: rate-limit errors |
| `mode=ro` + `query_only` | evals | Read-only execution | Evaluation can never change data | — |
| SHA-256 hashes | evals | Provenance | Prove which code/data produced results | — |
| `benchmark_version=4` | `eval_set.py` | Question-set version | Don't compare different sets | — |
| Version pins | `requirements.txt` | Library versions | APIs (LangChain, sqlglot AST) change between versions | Unpinned: code may break |
| `primaryColor="#0B6E76"` | `config.toml` | Brand teal | Matches chat header and send button | Visual only |


# Glossary

- **AST (Abstract Syntax Tree)** — a tree representation of code that shows its structure.
- **Backoff** — waiting before retrying, often longer each time.
- **Bipartite matching** — pairing items from two groups so each pair is valid and no item is used twice.
- **CTE (`WITH`)** — a named temporary result inside a SQL query.
- **Defense in depth** — several independent safety layers.
- **Execution accuracy** — judging SQL by whether its results match the reference results.
- **Foreign key** — a column that points to another table's primary key.
- **Grounding** — giving a model real facts (here, the schema) to base its answer on.
- **Hallucination** — an LLM producing confident but false content (e.g. a column that doesn't exist).
- **Holdout set** — test data not used during development, to measure generalisation.
- **JSON Schema** — a formal description of what a JSON object must look like.
- **LLM** — Large Language Model; predicts text token by token.
- **Mocking** — replacing a real component (like the LLM) with a fake in tests.
- **Overfitting** — doing well on the data you tuned on, worse on new data.
- **Parameterized query** — SQL with `?` placeholders; values passed separately.
- **Primary key** — a column that uniquely identifies a row.
- **Pydantic** — a Python library that defines and validates data shapes.
- **Rate limit** — a cap on how many API requests you can make in a time window.
- **Schema** — the list of tables, columns, types and relationships in a database.
- **Session state** — Streamlit's per-browser memory that survives re-runs.
- **SQL injection** — tricking an app into running attacker-written SQL.
- **sqlglot** — a Python SQL parser and transpiler.
- **Structured output** — forcing an LLM reply into a fixed format.
- **Temperature** — randomness setting for LLM output.
- **Text-to-SQL** — translating natural language questions into SQL.
- **Token** — a word or piece of a word, the unit an LLM reads and writes.
- **Window function** — a SQL calculation across related rows (`RANK`, `ROW_NUMBER`, `LAG`).
- **XSS (cross-site scripting)** — injecting script into a web page; prevented by escaping HTML.
