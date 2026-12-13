from pathlib import Path

target = "https://baego-1.onrender.com"
files = [
Path("baego_app/lib/main.dart"),
Path("baego_app/lib/baego_shell.dart"),
]

for p in files:
text = p.read_text(encoding="utf-8")
p.write_text(text.replace("https://??????.onrender.com", target), encoding="utf-8")

print("BOTH_UPDATED")
