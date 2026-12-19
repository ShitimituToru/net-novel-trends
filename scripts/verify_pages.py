"""公開されたページを Playwright で開き、グラフが描かれていることを確かめる。

  python scripts/verify_pages.py https://<user>.github.io/net-novel-trends/
"""
import sys

from playwright.sync_api import sync_playwright

url = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1200, "height": 900})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(url, wait_until="networkidle")
    pg.wait_for_function("document.querySelectorAll('#chart-genre svg path').length > 5", timeout=30000)
    counts = {c: pg.evaluate(f"document.querySelectorAll('#{c} svg path').length")
              for c in ("chart-genre", "chart-kw", "chart-flags", "chart-missing")}
    updated = pg.text_content("#updated")
    footer = pg.text_content("footer")
    rising_rows = pg.evaluate("document.querySelectorAll('#table-rising tbody tr').length")
    pg.click("#kind button:nth-child(2)")  # 週間に切り替え
    pg.wait_for_timeout(1500)
    updated_w = pg.text_content("#updated")
    b.close()

print("グラフの描画要素:", counts)
print("期間:", updated, "/", updated_w)
print("急上昇語の行数:", rising_rows)
ok = (all(v > 5 for v in counts.values()) and not errors and "なろうデベロッパー" in footer
      and "ヒナプロジェクト" in footer and "週間" in updated_w)
if errors:
    print("ページのエラー:", errors)
print("結果:", "OK" if ok else "NG")
sys.exit(0 if ok else 1)
