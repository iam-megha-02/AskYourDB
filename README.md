# AskYourDB

AskYourDB turns plain-English questions into SQL queries, helping you explore your data without writing SQL yourself. View the generated query, see the results, and ask follow-up questions in one place.

https://github.com/user-attachments/assets/9964b3c7-864c-4eb7-85ba-496f2a12010f

[Try the live demo](https://askyourdb-bjuekrtwwfgq5dtacgswyy.streamlit.app)

## Main features

- Chat with your database and view the generated SQL.
- Upload SQLite files up to 50 MB and explore their tables.
- Ask follow-up questions using recent conversation history.
- Add or update data through forms and review changes before applying them.
- Retry failed AI responses and queries, with a check for limits that could hide tied results.

## How it works

```text
Question -> AI generates SQL -> Query checks -> SQLite -> Result and explanation
```

The app uses the database's tables and columns to guide the AI. It blocks generated table-structure changes and requires confirmation for generated writes. Updates and deletes must include a `WHERE` condition.

**Tech stack:** Python, Streamlit, Groq, LangChain, SQLite, Pydantic, sqlglot, Pandas, and Faker.

## Run locally

Open PowerShell in the project folder:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a `.env` file with your Groq API key:

```text
GROQ_API_KEY=your_key_here
```

Then start the app:

```powershell
python -m streamlit run app.py
```

Keep your API key private. The `.env` file is excluded from Git.

## Sample data

The app starts with `data/ecommerce.db`, which contains customers, products, orders, and order items. Try: **"Which products have never been ordered?"**

You can also upload `data/library_demo.db` from the **Upload DB** tab. Try **"How many books are there?"** The expected answer is **12**. Use **Reset to sample DB** to switch back.

## Accuracy and testing

Two custom evaluations compare the app's answers with reference SQL results:

| Metric | E-commerce: 30 development questions | Library: 20 new questions |
|---|---:|---:|
| First-attempt accuracy | 21/30 - **70%** | 15/20 - **75%** |
| Accuracy after retries | 30/30 - **100%** | 17/20 - **85%** |
| SQL execution success | 30/30 - **100%** | 19/20 - **95%** |
| Formatting retry recovery | 9/9 - **100%** | 2/3 - **66.7%** |

The development run also recovered 1/1 SQL execution errors and passed 2/2 request-handling checks. The library run had no SQL execution errors and did not include those separate request-handling checks.

The library questions use natural wording without SQL instructions. Questions, reference answers, and scoring rules were fixed before testing; the app's prompts and retry logic were unchanged. Extra answer columns are allowed, but the requested values and all answer rows must match. The library schema had previously been used for five demo questions, so it is not a completely unseen database.

Three library questions failed: one produced no usable SQL, one left out zero-count genres, and one returned 0 October loans instead of 5. This shows why SQL that runs successfully can still give a wrong answer.

**These are single runs on small custom test sets, not official benchmark scores or guarantees of future accuracy.**

Run either evaluation:

```powershell
python -m tests.eval_set --delay 12
python -m tests.eval_library_holdout --delay 12
```

Run the code tests without AI calls:

```powershell
python -m unittest tests.test_eval_scoring tests.test_structured_output tests.test_sql_pipeline tests.test_library_holdout
```

Evaluation reports are saved in `tests/results/`.

## Limitations

- AI-generated SQL can still be incorrect, and API requests can fail or hit rate limits.
- Uploads are intended for local or single-user use.
- Database structure, sample rows, and query results may be sent to Groq. Use non-sensitive data.
