# The story so far (SQLite, chats/memory.db): old messages of a long chat folded into a running summary written by the
# voice model, so the voice sees  the chat's system prompt -> summary -> last KEEP messages  instead of losing old turns.
# What she remembers lives in ev2mem.py (the tree); the old facts keeper was removed 2026-12-16.
import sqlite3, os, hashlib, datetime, threading
import prompts as P      # every text a model reads

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "chats", "memory.db")
TRIGGER, KEEP, CHUNK = 30, 20, 10        # compact when > TRIGGER messages; keep KEEP raw; summary grows in CHUNK steps
MAX_SUMMARY = 3500                        # chars; longer summaries are re-compressed
_lock = threading.Lock()

def _db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS summaries (chat TEXT, last_hash TEXT, n_covered INTEGER, text TEXT, created TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS s_chat ON summaries(chat)")
    return c

def mh(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]

def summary(chat):
    """The newest summary: {id, covered, text, created} or None."""
    with _lock, _db() as c:
        r = c.execute("SELECT rowid, n_covered, text, created FROM summaries WHERE chat=? ORDER BY rowid DESC LIMIT 1", (chat,)).fetchone()
    return {"id": r[0], "covered": r[1], "text": r[2], "created": r[3]} if r else None

def last_summary(chat):
    """The newest summary text, or '' (for her life generator: what has been going on)."""
    s = summary(chat)
    return s["text"] if s else ""

def set_summary(chat, sid, text):
    with _lock, _db() as c:
        c.execute("UPDATE summaries SET text=? WHERE chat=? AND rowid=?", (text, chat, int(sid)))

def drop_summaries(chat):
    """The summary is rebuilt from scratch on the next turn."""
    with _lock, _db() as c:
        c.execute("DELETE FROM summaries WHERE chat=?", (chat,))

def forget_chat(chat):
    with _lock, _db() as c:
        c.execute("DELETE FROM summaries WHERE chat=?", (chat,))

# ---------------------------------------------------------------- compaction

def _render(msgs, user, char):
    return "\n\n".join(f"{user if m['role'] == 'user' else char}: {m['content']}" for m in msgs)

def _summarize(call_voice, prev, msgs, user, char):
    task = P.SUM_TASK.format(prev=prev or P.SUM_NO_PREV, msgs=_render(msgs, user, char), limit=MAX_SUMMARY)
    out, _ = call_voice([{"role": "system", "content": P.SUM_SYSTEM}, {"role": "user", "content": task}],
                        max_tokens=6000, temperature=0.2, timeout=300)
    return (out.get("summary") or "").strip()

LATE_MAX = 50        # background mode: up to this many raw messages are sent while the new summary is being written
_summarizing = set()

def compact(chat, conv, call_voice, user, char, log=print, background=False):
    """Returns (summary_text or None, messages_to_send). Never raises: on failure falls back to the last 30 messages.
    background=True: the reply does not wait for a new summary. It goes with the newest summary that still fits and the
    raw messages after it (up to LATE_MAX), and the summary is written in a thread for the next turn."""
    if len(conv) <= TRIGGER:
        return None, conv
    cut = ((len(conv) - KEEP) // CHUNK) * CHUNK       # messages [0:cut] go into the summary; stable in CHUNK steps
    hashes = [mh(m["content"]) for m in conv]
    try:
        with _lock, _db() as c:
            rows = c.execute("SELECT last_hash, n_covered, text FROM summaries WHERE chat=? ORDER BY rowid DESC", (chat,)).fetchall()
        # newest stored summary whose last covered message is still in this conversation (edits/trimming break the link)
        base_text, base_end = "", 0
        for last_hash, _, text in rows:
            idx = [i for i, x in enumerate(hashes[:cut]) if x == last_hash]
            if idx:
                base_text, base_end = text, idx[-1] + 1
                break
        if base_end == cut:
            return base_text, conv[cut:]
        if background:
            with _lock:
                start = chat not in _summarizing
                if start: _summarizing.add(chat)
            if start:
                def run(conv=list(conv)):
                    try: compact(chat, conv, call_voice, user, char, log)
                    finally:
                        with _lock: _summarizing.discard(chat)
                threading.Thread(target=run, daemon=True).start()
            late = conv[base_end:]
            return (base_text or None), (late if len(late) <= LATE_MAX else conv[-LATE_MAX:])
        new = conv[base_end:cut]
        log(f"[memory] {chat}: compacting messages {base_end}..{cut} ({len(new)} new) into the summary")
        text = _summarize(call_voice, base_text, new, user, char)
        if not text:
            raise ValueError("empty summary")
        if len(text) > MAX_SUMMARY * 1.3:
            text = _summarize(call_voice, text, [], user, char) or text
        with _lock, _db() as c:
            c.execute("INSERT INTO summaries VALUES (?,?,?,?,?)",
                      (chat, hashes[cut - 1], cut, text, datetime.datetime.now().isoformat(timespec="seconds")))
        return text, conv[cut:]
    except Exception as e:
        log(f"[memory] compaction failed ({e}); sending the last 30 messages without a summary")
        return None, conv[-30:]
