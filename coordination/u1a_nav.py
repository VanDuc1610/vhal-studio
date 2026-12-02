"""U1a: các nút cũ nay nằm trong menu (Dự án ▾, Công cụ ▾, Thao tác ⋯) hoặc ngăn phải (Thuộc tính/Code/Serial).
Script nghiệm thu gọi `find(p, sel, click_xy)` để lấy tâm phần tử. Nếu phần tử đang ẩn, hàm mở menu cha bằng chuột thật trước;
phép kiểm của script không đổi.
`click_xy(x, y)` là hàm click chuột thật của từng script."""
import asyncio
import json

PARENT = {
    "#btn-project-new": "#btn-open-menu", "#btn-project-save": "#btn-open-menu", "#btn-menu-wifi-config": "#btn-open-menu",
    "#dock-tab-bus": "#btn-tools-menu", "#dock-tab-power": "#btn-tools-menu", "#dock-tab-network": "#btn-tools-menu",
    "#dock-tab-wiring": "#btn-tools-menu", "#dock-tab-board": "#btn-tools-menu", "#dock-tab-labs": "#btn-tools-menu",
    "#btn-feasibility-report": "#btn-tools-menu",
    "#btn-3d-top": "#btn-stage-actions", "#btn-3d-mounts": "#btn-stage-actions", "#btn-3d-xray": "#btn-stage-actions",
    "#btn-wiring-clear": "#btn-stage-actions", "#btn-wiring-reset": "#btn-stage-actions",
    "#dock-tab-code": "#btn-right-drawer-toggle", "#dock-tab-serial": "#btn-right-drawer-toggle",
}
ALIAS = {"#btn-wifi-config": "#btn-menu-wifi-config"}

_RECT = """(sel => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect();
  if (r.width <= 0 || r.height <= 0 || e.closest('[hidden]')) return null;
  return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, l: r.left, t: r.top}; })"""

DRAWER_OPEN = "!!(document.getElementById('studio-right-drawer') && !document.getElementById('studio-right-drawer').hidden)"

# Điểm (x, y) bị ngăn phải (hoặc bảng thuộc tính cũ) che -> trả tâm nút đóng, không bị che -> null
COVER_JS = """((x, y) => { const d = document.getElementById('studio-right-drawer');
  const i = d && !d.hidden ? d : document.getElementById('studio-inspector'); if (!i || i.hidden) return null;
  const e = document.elementFromPoint(x, y); if (!e || !i.contains(e)) return null;
  const b = document.getElementById(d && !d.hidden ? 'btn-right-drawer-close' : 'btn-inspector-close'); if (!b) return null;
  const r = b.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })"""


async def rect(p, sel):
    return await p.js(f"{_RECT}({json.dumps(sel)})")


async def find(p, sel, click_xy):
    """Trả (sel_thật, rect) hoặc (sel, None)."""
    r = await rect(p, sel)
    if r:
        return sel, r
    if sel == "#btn-dock-toggle" and await p.js(DRAWER_OPEN):
        sel = "#btn-right-drawer-close"
        return sel, await rect(p, sel)
    sel = ALIAS.get(sel, sel)
    parent = PARENT.get(sel)
    if parent:
        r = await rect(p, sel)
        if r:
            return sel, r
        op = await rect(p, parent)
        if op:
            await click_xy(op["x"], op["y"])
            await asyncio.sleep(0.25)
            return sel, await rect(p, sel)
    return sel, None


async def cover(p, x, y):
    return await p.js(f"{COVER_JS}({x}, {y})")


async def close_drawer(p, click_xy):
    """Đóng ngăn phải nếu đang mở (U1a), nếu không thì đóng bảng thuộc tính cũ. Trả True nếu đã bấm."""
    for sel in ("#btn-right-drawer-close", "#btn-inspector-close"):
        if sel == "#btn-right-drawer-close" and not await p.js(DRAWER_OPEN):
            continue
        r = await rect(p, sel)
        if r:
            await click_xy(r["x"], r["y"])
            await asyncio.sleep(0.3)
            return True
    return False
