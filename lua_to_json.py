"""
Convert the PoB2 passive tree `tree.lua` into a JSON file we can load fast.

The PoB tree is a pure-data Lua table (no functions / no expressions), so a
small recursive-descent parser for the Lua-table subset is sufficient and
robust. We parse the WHOLE `return { ... }` table, then dump it to JSON.

Defaults read/write ./data/poe2_tree.{lua,json} next to this script. Override
with positional args:
    python lua_to_json.py [SRC.lua] [DST.json]

To refresh the bundled tree data, grab the latest TreeData lua from
PathOfBuildingCommunity/PathOfBuilding-PoE2 and re-run this.
"""
import argparse
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(_HERE, "data", "poe2_tree.lua")
DST = os.path.join(_HERE, "data", "poe2_tree.json")


class LuaParser:
    def __init__(self, text):
        self.s = text
        self.i = 0
        self.n = len(text)

    def error(self, msg):
        ctx = self.s[max(0, self.i - 40):self.i + 40]
        raise ValueError(f"{msg} at pos {self.i}: ...{ctx!r}...")

    def skip_ws(self):
        s, n = self.s, self.n
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n":
                self.i += 1
            elif c == "-" and self.i + 1 < n and s[self.i + 1] == "-":
                # comment: -- ... to end of line (PoB data has none, but be safe)
                self.i += 2
                while self.i < n and s[self.i] != "\n":
                    self.i += 1
            else:
                break

    def parse(self):
        self.skip_ws()
        # optional leading "return"
        if self.s.startswith("return", self.i):
            self.i += len("return")
            self.skip_ws()
        val = self.parse_value()
        return val

    def parse_value(self):
        self.skip_ws()
        c = self.s[self.i]
        if c == "{":
            return self.parse_table()
        if c == '"':
            return self.parse_string()
        if c == "t" and self.s.startswith("true", self.i):
            self.i += 4
            return True
        if c == "f" and self.s.startswith("false", self.i):
            self.i += 5
            return False
        if c == "n" and self.s.startswith("nil", self.i):
            self.i += 3
            return None
        # number
        return self.parse_number()

    def parse_string(self):
        # assumes current char is opening quote "
        s, n = self.s, self.n
        self.i += 1  # skip opening quote
        out = []
        while self.i < n:
            c = s[self.i]
            if c == "\\":
                nxt = s[self.i + 1]
                mapping = {
                    "n": "\n", "t": "\t", "r": "\r", '"': '"',
                    "\\": "\\", "'": "'", "a": "\a", "b": "\b",
                    "f": "\f", "v": "\v", "0": "\0",
                }
                if nxt in mapping:
                    out.append(mapping[nxt])
                    self.i += 2
                else:
                    # unknown escape -> keep char literally
                    out.append(nxt)
                    self.i += 2
            elif c == '"':
                self.i += 1
                return "".join(out)
            else:
                out.append(c)
                self.i += 1
        self.error("unterminated string")

    def parse_number(self):
        s, n = self.s, self.n
        start = self.i
        while self.i < n and s[self.i] in "0123456789+-.eExXabcdefABCDEF":
            self.i += 1
        tok = s[start:self.i]
        if tok == "":
            self.error("expected value")
        try:
            if tok.lower().startswith("0x"):
                return int(tok, 16)
            if "." in tok or "e" in tok or "E" in tok:
                return float(tok)
            return int(tok)
        except ValueError:
            self.error(f"bad number {tok!r}")

    def parse_table(self):
        # current char is "{"
        self.i += 1  # skip {
        result = {}
        array = []
        is_array_only = True
        while True:
            self.skip_ws()
            if self.s[self.i] == "}":
                self.i += 1
                break
            key = None
            if self.s[self.i] == "[":
                # [key]=value  -- key is number or string
                self.i += 1
                self.skip_ws()
                if self.s[self.i] == '"':
                    key = self.parse_string()
                else:
                    key = self.parse_number()
                self.skip_ws()
                if self.s[self.i] != "]":
                    self.error("expected ]")
                self.i += 1
                self.skip_ws()
                if self.s[self.i] != "=":
                    self.error("expected = after [key]")
                self.i += 1
                is_array_only = False
            else:
                # could be identifier=value, or a bare array value
                save = self.i
                ident = self.read_identifier()
                self.skip_ws()
                if ident is not None and self.i < self.n and self.s[self.i] == "=":
                    key = ident
                    self.i += 1  # skip =
                    is_array_only = False
                else:
                    # bare value
                    self.i = save
                    key = None
            value = self.parse_value()
            if key is None:
                array.append(value)
            else:
                result[key] = value
            self.skip_ws()
            if self.i < self.n and self.s[self.i] in ",;":
                self.i += 1
        # Decide representation. If only bare values were present, return list.
        if is_array_only and not result:
            return array
        # Mix: fold array values under integer keys (1-based, Lua style)
        if array:
            for idx, v in enumerate(array, start=1):
                result.setdefault(idx, v)
        return result

    def read_identifier(self):
        s, n = self.s, self.n
        start = self.i
        if self.i < n and (s[self.i].isalpha() or s[self.i] == "_"):
            self.i += 1
            while self.i < n and (s[self.i].isalnum() or s[self.i] == "_"):
                self.i += 1
            return s[start:self.i]
        return None


def normalize_keys(obj):
    """JSON object keys must be strings; convert int keys to str recursively."""
    if isinstance(obj, dict):
        return {str(k): normalize_keys(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [normalize_keys(v) for v in obj]
    return obj


def main():
    ap = argparse.ArgumentParser(description="Convert PoB2 tree.lua -> JSON")
    ap.add_argument("src", nargs="?", default=SRC, help="input tree.lua path")
    ap.add_argument("dst", nargs="?", default=DST, help="output .json path")
    args = ap.parse_args()

    with open(args.src, "r", encoding="utf-8") as f:
        text = f.read()
    parser = LuaParser(text)
    data = parser.parse()
    data = normalize_keys(data)
    os.makedirs(os.path.dirname(os.path.abspath(args.dst)), exist_ok=True)
    with open(args.dst, "w", encoding="utf-8") as f:
        json.dump(data, f)
    nodes = data.get("nodes", {})
    print(f"Parsed OK. Top-level keys: {sorted(data.keys())}")
    print(f"Node count: {len(nodes)}")
    print(f"Saved JSON -> {args.dst}")


if __name__ == "__main__":
    main()
