from pathlib import Path
p = Path("tests/test_fabric_colar.py"); s = p.read_text(encoding="utf-8")
a = s.index('.replace("\r\n", "'); b = s.index("\n\n\ndef test_pacote_gera")
s = s[:a] + '.replace(chr(13) + chr(10), chr(10))' + s[b:]
p.write_text(s, encoding="utf-8")
