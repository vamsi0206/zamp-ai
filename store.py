"""Run history: Supabase when its keys are set, otherwise a local SQLite file."""
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()
IST = timezone(timedelta(hours=5, minutes=30))


def cloud():
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY")
    if url and key:
        from supabase import create_client
        return create_client(url, key).table("runs")


def local(sql, args=()):
    con = sqlite3.connect("history.db")
    con.row_factory = sqlite3.Row
    with con:
        con.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, time TEXT,"
                    " prospect TEXT, company TEXT, status TEXT, details TEXT)")
        cur = con.execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
    con.close()
    return rows, cur.lastrowid


def save(prospect, company, status, data):
    row = {"time": datetime.now(IST).strftime("%d %b %H:%M"), "prospect": prospect,
           "company": company, "status": status, "details": json.dumps(data)}
    if (table := cloud()) is not None:
        return table.insert(row).execute().data[0]["id"]
    return local("INSERT INTO runs (time, prospect, company, status, details)"
                 " VALUES (?,?,?,?,?)", tuple(row.values()))[1]


def get(run_id):
    if (table := cloud()) is not None:
        row = table.select("*").eq("id", run_id).execute().data[0]
    else:
        row = local("SELECT * FROM runs WHERE id=?", (run_id,))[0][0]
    return row["status"], json.loads(row["details"])


def update(run_id, status, data):
    if (table := cloud()) is not None:
        table.update({"status": status, "details": json.dumps(data)}).eq("id", run_id).execute()
    else:
        local("UPDATE runs SET status=?, details=? WHERE id=?",
              (status, json.dumps(data), run_id))


def all_runs():
    columns = "id, time, prospect, company, status"
    if (table := cloud()) is not None:
        return table.select(columns).order("id", desc=True).execute().data
    return local(f"SELECT {columns} FROM runs ORDER BY id DESC")[0]