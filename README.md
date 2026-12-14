# CEDP Semantic Studio

A Streamlit app for generating, reviewing, and exporting AI-generated descriptions for Databricks Unity Catalog tables. Built for the Clickstream Engagement Data Product (CEDP) team.

Supports Delta tables, DLT streaming tables, and materialized views.

---

## Workflow

```
Connect → Browse → Generate → Review → Export → Apply in Databricks
```

### 1. Connect
Enter your Databricks workspace URL and personal access token in the **☁️ Databricks Connection** sidebar panel. The app stores credentials in the session only — nothing is written to disk.

Paste your **Anthropic API Key** in the same panel to enable AI generation. The app auto-loads the key and proxy URL from `~/.claude/settings.json` if present, so no extra configuration is needed in most setups.

If you have a `.env` file with `DATABRICKS_HOST` and `DATABRICKS_TOKEN`, those values pre-fill the form automatically.

### 2. Browse
Select a **Catalog → Schema → Table** from the cascading dropdowns. The app uses the Unity Catalog REST API to list objects you have access to — tables or schemas you cannot see are silently skipped.

### 3. Generate & Humanize
Click **⚡ Generate & Humanize** in the sidebar. The app:
- Generates a **table-level overview** in a structured multi-section format (Description, Grain, Purpose, Join Keys, Columns, Example Query Pattern)
- Generates **column descriptions** tailored to clickstream / digital behavioral analytics data
- Runs a rule-based post-processor (`humanize.py`) to remove AI-sounding language — no extra API call

Columns are batched in groups of 15 to stay within token limits. Large tables automatically split failing batches further.

You can choose between three Claude models in the sidebar:

| Model | Best for |
|---|---|
| **Sonnet 4.6** (default) | Fast, accurate business descriptions |
| **Opus 4.8** | Highest quality, more detail |
| **Haiku 4.5** | Fastest, lowest cost — good for large batches |

### 4. Review and Edit
Descriptions appear in an editable grid. You can:
- Edit the **table overview** text area at the top
- Edit any column description directly in its text area
- Click **✨** on any row to re-humanize that text after manual edits

#### Team review via Excel
1. Click **Download Review File (.xlsx)** — exports a spreadsheet with the table overview and all proposed column descriptions
2. Share with stakeholders — reviewers fill in the yellow `reviewer_approved` (Yes/No) and `reviewer_notes` columns
3. Upload the completed file using **Import Reviewed File** — approved descriptions load back into the grid

### 5. Export as PySpark
Once descriptions are ready, use the **📋 Export as PySpark** section:

| Button | What it exports |
|---|---|
| **⬇ Download (All)** | All non-empty descriptions |
| **⬇ Download (Approved only)** | Only reviewer-approved descriptions (appears after import) |

Use **Preview PySpark** to expand and copy the script directly — no download needed for quick paste into a notebook.

### 6. Apply in Databricks
Paste the script into a Databricks notebook cell and run it:

```python
# Column descriptions for my_catalog.clickstream.fact_page_views
# Generated 2026-08-28 09:14

from pyspark.sql import SparkSession
spark = SparkSession.builder.getOrCreate()

spark.sql("""COMMENT ON TABLE `my_catalog`.`clickstream`.`fact_page_views` IS \"Captures page view events at hit level, including session context, page metadata, and visit attribution.\"""")

spark.sql("""COMMENT ON COLUMN `my_catalog`.`clickstream`.`fact_page_views`.`hitKey` IS \"Unique identifier for a hit or event.\"""")
spark.sql("""COMMENT ON COLUMN `my_catalog`.`clickstream`.`fact_page_views`.`sessionId` IS \"Surrogate key identifying the user session.\"""")
```

`COMMENT ON TABLE` and `COMMENT ON COLUMN` work for Delta tables, DLT streaming tables, and materialized views.

---

## Setup (first time)

### 1. Clone the repo

```
git clone <repo-url>
cd cedp-semantic-studio
```

### 2. Create a virtual environment and install dependencies

```
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Mac / Linux
pip install -r requirements.txt
```

### 3. Configure credentials

Copy the example config and fill in your values:

```
copy .env.example .env        # Windows
cp .env.example .env          # Mac / Linux
```

| Variable | Required | Description |
|---|---|---|
| `DATABRICKS_WAREHOUSE_ID` | Yes | Last segment of the SQL warehouse HTTP path in Databricks UI → SQL Warehouses → Connection details |
| `DATABRICKS_HOST` | No | Workspace URL — e.g. `https://adb-1234567890.azuredatabricks.net` (can also be typed in the UI) |
| `DATABRICKS_TOKEN` | No | Databricks personal access token (can also be typed in the UI) |
| `ANTHROPIC_API_KEY` | No | Anthropic API key — auto-loaded from `~/.claude/settings.json` if Claude Code is configured |
| `ANTHROPIC_BASE_URL` | No | Corporate proxy URL — auto-loaded from `~/.claude/settings.json` if present |

### 4. Run the app

```
python -m streamlit run app.py
```

The app opens at `http://localhost:8501`.

### 5. Stop the app

Press **Ctrl+C** in the terminal, or click **⏹ Stop Server** at the bottom of the sidebar.

---

## How humanize works

After AI generation, `humanize.py` cleans up descriptions with a rule-based post-processor (no extra LLM call):

- Swaps AI vocabulary for plain English (`bolstered` → `supported`, `leverage` → `use`, etc.)
- Removes filler phrases (`It is worth noting that…`, `highlighting its significance`)
- Fixes unnatural constructions (`serves as` → `is`, `showcasing` → `showing`)

Click **✨** on any column row to re-run humanize after a manual edit.

---

## Permissions required

| Privilege | Required for |
|---|---|
| `USE CATALOG` | Browsing schemas |
| `USE SCHEMA` | Browsing tables |
| `SELECT` on the table | Reading column metadata |

Write access (`MODIFY`) is not required — descriptions are applied manually via the exported PySpark script, using whichever account runs the notebook.

---

## Team sharing

Each team member follows the same setup steps and uses their own personal access token — this ensures the app respects individual Unity Catalog permissions. People only see catalogs, schemas, and tables they have access to.
