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

Results from the latest completed custom evaluation. Answers were compared with reference SQL results on the sample e-commerce database.

| Metric | What it measures | Result |
|---|---|---:|
| First-attempt accuracy | Correct answers without retries | 11/18 — **61.1%** |
| Final accuracy | Correct answers after allowed retries | 18/18 — **100%** |
| SQL execution success | Queries that ran successfully | 18/18 — **100%** |
| Formatting retry recovery | Failed response formats recovered to correct answers | 7/7 — **100%** |
| Request handling | Unrelated question declined or write routed for confirmation | 1/2 — **50%** |

The delete-request check failed because the AI returned an invalid response; no data was deleted. No database-error or tie-correction recovery was needed in this particular benchmark run.

Separately, **22 code tests passed**, and the library browser test returned **5/5 correct answers**, including both tied books. Upload and reset also worked.

**These are results from a small custom test set, not an official benchmark or a guarantee of future accuracy.** Results can vary between runs.

Run the evaluation:

```powershell
python -m tests.eval_set --delay 12
```

Run the code tests without AI calls:

```powershell
python -m unittest tests.test_eval_scoring tests.test_structured_output tests.test_sql_pipeline
```

Evaluation reports are saved in `tests/results/`.

## Limitations

- AI-generated SQL can still be incorrect, and API requests can fail or hit rate limits.
- Uploads are intended for local or single-user use.
- Database structure, sample rows, and query results may be sent to Groq. Use non-sensitive data.
