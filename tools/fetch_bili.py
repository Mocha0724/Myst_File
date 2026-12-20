import json, re, subprocess, sys, time, os

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

def fetch_html(id_):
    url = f"https://www.bilibili.com/read/mobile?id={id_}"
    for attempt in range(3):
        r = subprocess.run(["curl", "-s", "-m", "30", "-L",
                            "-H", "User-Agent: " + UA,
                            url], capture_output=True, text=True)
        h = r.stdout
        if "__INITIAL_STATE__" in h and "MODULE_TYPE_CONTENT" in h:
            return h
        time.sleep(2)
    return None

def node_text(node):
    t = node.get("type")
    if t == "TEXT_NODE_TYPE_WORD":
        w = node.get("word") or {}
        words = w.get("words", "")
        style = w.get("style") or {}
        if style.get("bold"):
            return "**" + words + "**"
        return words
    if t == "TEXT_NODE_TYPE_RICH":
        rich = node.get("rich") or {}
        if rich.get("type") == "RICH_NODE_TYPE_LINK":
            return (rich.get("text") or "") + "(" + (rich.get("uri") or "") + ")"
        return rich.get("text", "")
    if t == "TEXT_NODE_TYPE_FORMULA":
        return (node.get("formula") or {}).get("text", "")
    return ""

def para_to_md(para):
    heading = para.get("heading")
    if heading:
        text = "".join(node_text(n) for n in (heading.get("nodes") or []))
        return "#" * min(heading.get("level", 1), 6) + " " + text.strip()
    text = para.get("text") or {}
    nodes = text.get("nodes") or []
    if not nodes:
        return ""
    s = "".join(node_text(n) for n in nodes)
    fmt = para.get("format") or {}
    indent = fmt.get("indent") or {}
    n = indent.get("indent", 0)
    if n and n > 0:
        s = "    " * min(n, 8) + s
    return s

def parse_content(h):
    m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});\(function", h, re.S)
    if not m:
        return None
    d = json.loads(m.group(1))
    detail = (d.get("opus") or {}).get("detail") or d.get("detail")
    if not detail:
        return None
    basic = detail["basic"]
    title = basic.get("title", "").replace(" - 哔哩哔哩", "")
    lines = []
    for mod in detail["modules"]:
        if mod.get("module_type") == "MODULE_TYPE_TITLE":
            mt = mod.get("module_title") or {}
            title = mt.get("text") or title
        elif mod.get("module_type") == "MODULE_TYPE_CONTENT":
            for para in (mod.get("module_content") or {}).get("paragraphs") or []:
                lines.append(para_to_md(para))
    return title, lines

def main():
    targets = json.load(open("data/target_list.json"))
    by_id = {a["id"]: a for a in targets}
    for id_ in [int(x) for x in sys.argv[1:]]:
        a = by_id[id_]
        h = fetch_html(id_)
        if not h:
            print(f"FAIL_FETCH {id_}")
            continue
        parsed = parse_content(h)
        if not parsed:
            print(f"FAIL_PARSE {id_}")
            continue
        title, lines = parsed
        body = "\n\n".join([title, "八爪小喵"] +
                           [l for l in lines if l.strip()])
        content = (
            "---\n"
            f"id: {id_}\n"
            f'title: "{a["title"]}"\n'
            f"series: {a['series']}\n"
            f"source: https://www.bilibili.com/read/cv{id_}\n"
            f"words: {a['words']}\n"
            f"publish_time: {a['publish_time']}\n"
            "---\n"
            + body + "\n"
        )
        out_dir = os.path.join("data", "articles", a["series"])
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, f"{id_}.md"), "w", encoding="utf-8") as f:
            f.write(content)
        print(f"OK {id_} paras={len(lines)} chars={len(body)}")

if __name__ == "__main__":
    main()
