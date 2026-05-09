#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
main.py — генератор схемы процесса.
Читает process.txt → создаёт diagram.html.

Запуск:
    python main.py
"""

import json
import os
import sys
import html as _html
from datetime import datetime

# Исправляем кодировку вывода для Windows-терминалов
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ─── Константы макета (пиксели) ───────────────────────────────────────────────
PAD           = 35    # внешний отступ SVG
BLOCK_W       = 125   # ширина блоков A и B
BLOCK_H       = 54    # высота блоков A и B
CENTER_W      = 155   # ширина центрального блока
CENTER_H      = 68    # высота центрального блока
DIR_W         = 148   # ширина блока направления
DIR_H         = 42    # высота блока направления
ITEM_H        = 26    # высота одной строки подпункта
ITEM_GAP      = 5     # зазор между подпунктами
ITEMS_W       = 195   # ширина зоны подпунктов (текст)
DIR_GROUP_GAP = 30    # вертикальный зазор между группами направлений
H_GAP         = 52    # горизонтальный зазор между колонками

# Цветовая палитра веток
COLORS = [
    '#3498DB', '#E67E22', '#2ECC71', '#9B59B6',
    '#E74C3C', '#1ABC9C', '#F39C12', '#16A085',
    '#8E44AD', '#D35400',
]


# ─── Вспомогательные функции ──────────────────────────────────────────────────

def esc(text):
    """Экранирует спецсимволы HTML/XML."""
    return _html.escape(str(text))


def split_text(text, max_chars=17):
    """
    Делит длинный текст на 1–2 строки для вписывания в блок.
    Ищет пробел ближайший к середине строки.
    """
    if len(text) <= max_chars:
        return [text]
    mid = len(text) // 2
    best, best_d = None, len(text)
    for i, ch in enumerate(text):
        if ch == ' ' and abs(i - mid) < best_d:
            best_d, best = abs(i - mid), i
    if best:
        return [text[:best], text[best + 1:]]
    # Нет пробела — принудительный разрыв
    return [text[:max_chars], text[max_chars:]]


def svg_text(cx, cy, text, size=13, fill='white', weight='bold', max_chars=17):
    """
    Возвращает SVG-тег <text> с горизонтальным и вертикальным центрированием.
    При необходимости разбивает текст на 2 строки через <tspan>.
    """
    lines = split_text(text, max_chars)
    attrs = (f'text-anchor="middle" font-size="{size}" '
             f'font-weight="{weight}" fill="{fill}"')
    if len(lines) == 1:
        return (f'<text x="{cx:.1f}" y="{cy:.1f}" {attrs} '
                f'dominant-baseline="central">{esc(lines[0])}</text>')
    # Две строки: верхняя и нижняя, с интервалом = size * 1.4
    dy = size * 0.72
    return (f'<text {attrs}>'
            f'<tspan x="{cx:.1f}" y="{cy - dy:.1f}" '
            f'dominant-baseline="central">{esc(lines[0])}</tspan>'
            f'<tspan x="{cx:.1f}" y="{cy + dy:.1f}" '
            f'dominant-baseline="central">{esc(lines[1])}</tspan>'
            f'</text>')


# ─── Парсинг файла ────────────────────────────────────────────────────────────

def _parse_lines(lines):
    """
    Разбирает список строк.  Вызывается рекурсивно для subprocess-блоков.

    Каждый item в directions — dict:
        { 'title': str, 'input': str|None, 'transform': str|None,
          'output': str|None, 'subprocess': dict|None }
    """
    data = {'A': '', 'center': '', 'B': '', 'directions': []}
    current_dir = None
    i = 0

    while i < len(lines):
        raw      = lines[i]
        rstripped = raw.rstrip('\n').rstrip('\r')
        line     = rstripped.lstrip()
        indent   = len(rstripped) - len(line)

        if not line or line.startswith('#'):
            i += 1
            continue

        low = line.lower()

        if indent == 0:
            if low.startswith('a:'):
                data['A'] = line[2:].strip()
            elif low.startswith('center:'):
                data['center'] = line[7:].strip()
            elif low.startswith('b:'):
                data['B'] = line[2:].strip()
            elif line.startswith('- ') and current_dir is not None:
                item = {
                    'title':     line[2:].strip(),
                    'input':     None,
                    'transform': None,
                    'output':    None,
                    'subprocess': None,
                }
                data['directions'][-1]['items'].append(item)
                i += 1
                # Читаем метаданные пункта — строки с ненулевым отступом
                while i < len(lines):
                    nr      = lines[i].rstrip('\n').rstrip('\r')
                    nline   = nr.lstrip()
                    nindent = len(nr) - len(nline)
                    if not nline or nline.startswith('#'):
                        i += 1
                        continue
                    if nindent == 0:
                        break
                    nlow = nline.lower()
                    if nlow.startswith('input:'):
                        item['input'] = nline[6:].strip()
                        i += 1
                    elif nlow.startswith('transform:'):
                        item['transform'] = nline[10:].strip()
                        i += 1
                    elif nlow.startswith('output:'):
                        item['output'] = nline[7:].strip()
                        i += 1
                    elif nlow.startswith('subprocess:'):
                        sp_kw_indent = nindent
                        i += 1
                        sp_lines = []
                        sp_base  = None
                        while i < len(lines):
                            sr   = lines[i].rstrip('\n').rstrip('\r')
                            sl   = sr.lstrip()
                            sind = len(sr) - len(sl)
                            if not sl:
                                if sp_lines:
                                    sp_lines.append('\n')
                                i += 1
                                continue
                            if sl.startswith('#'):
                                i += 1
                                continue
                            if sind <= sp_kw_indent:
                                break
                            if sp_base is None:
                                sp_base = sind
                            sp_lines.append(sr[sp_base:] + '\n')
                            i += 1
                        if sp_lines:
                            item['subprocess'] = _parse_lines(sp_lines)
                    else:
                        break
                continue  # i уже сдвинут внутренним циклом
            elif (line.endswith(':')
                  and not any(low.startswith(p) for p in ('a:', 'b:', 'center:'))):
                name = line[:-1].strip()
                data['directions'].append({'name': name, 'items': []})
                current_dir = name

        i += 1

    return data


def parse(path):
    """Читает process.txt и возвращает распарсенные данные."""
    with open(path, encoding='utf-8') as fh:
        return _parse_lines(fh.readlines())


# ─── Генерация SVG ────────────────────────────────────────────────────────────

def build_svg(data):
    """Строит и возвращает SVG-строку по разобранным данным."""
    dirs = data['directions']
    n    = len(dirs)

    def group_h(d):
        ni = len(d['items'])
        if ni == 0:
            return DIR_H
        return max(DIR_H, ni * ITEM_H + (ni - 1) * ITEM_GAP)

    gh       = [group_h(d) for d in dirs]
    total_bh = sum(gh) + max(0, n - 1) * DIR_GROUP_GAP

    svg_h = int(max(total_bh + 2 * PAD, CENTER_H + 2 * PAD, 300))
    mid_y = svg_h / 2.0

    x_A   = float(PAD)
    x_cen = x_A   + BLOCK_W  + H_GAP
    x_dir = x_cen + CENTER_W + H_GAP
    x_itm = x_dir + DIR_W    + 16
    x_B   = x_itm + ITEMS_W  + H_GAP
    svg_w = int(x_B + BLOCK_W + PAD)

    top = mid_y - total_bh / 2.0

    group_tops = []
    y = top
    for i in range(n):
        group_tops.append(y)
        y += gh[i] + DIR_GROUP_GAP

    dir_cy = [group_tops[i] + gh[i] / 2.0 for i in range(n)]

    e = []

    e.append('''<defs>
  <filter id="sh" x="-30%" y="-30%" width="160%" height="160%">
    <feDropShadow dx="1" dy="2" stdDeviation="3.5" flood-color="#00000033"/>
  </filter>
  <linearGradient id="gAB" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#4A5568"/>
    <stop offset="100%" stop-color="#2D3748"/>
  </linearGradient>
  <linearGradient id="gCen" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#2B6CB0"/>
    <stop offset="100%" stop-color="#1A4A7A"/>
  </linearGradient>
  <marker id="arr" markerWidth="9" markerHeight="7"
          refX="8" refY="3.5" orient="auto">
    <polygon points="0 0, 9 3.5, 0 7" fill="#4A5568"/>
  </marker>
</defs>''')

    e.append(f'<rect width="{svg_w}" height="{svg_h}" fill="#EDF2F7" rx="8"/>')

    # Все интерактивные элементы внутри viewport-группы (для pan/zoom)
    e.append('<g id="viewport">')

    # ── Стрелка A → center ────────────────────────────────────────────────────
    e.append(
        f'<line x1="{x_A + BLOCK_W:.1f}" y1="{mid_y:.1f}" '
        f'x2="{x_cen - 1:.1f}" y2="{mid_y:.1f}" '
        f'stroke="#4A5568" stroke-width="2.5" marker-end="url(#arr)"/>'
    )

    # ── Блок A ────────────────────────────────────────────────────────────────
    e.append(
        f'<rect x="{x_A:.1f}" y="{mid_y - BLOCK_H/2:.1f}" '
        f'width="{BLOCK_W}" height="{BLOCK_H}" rx="10" '
        f'fill="url(#gAB)" filter="url(#sh)"/>'
    )
    e.append(svg_text(x_A + BLOCK_W / 2, mid_y, data['A']))

    # ── Центральный блок ─────────────────────────────────────────────────────
    e.append(
        f'<rect x="{x_cen:.1f}" y="{mid_y - CENTER_H/2:.1f}" '
        f'width="{CENTER_W}" height="{CENTER_H}" rx="12" '
        f'fill="url(#gCen)" filter="url(#sh)"/>'
    )
    e.append(svg_text(x_cen + CENTER_W / 2, mid_y, data['center'], size=14, max_chars=16))

    # ── Ветки ─────────────────────────────────────────────────────────────────
    for i, d in enumerate(dirs):
        col       = COLORS[i % len(COLORS)]
        cy        = dir_cy[i]
        has_items = bool(d['items'])

        # Кривая Безье центр → блок направления (всегда видима)
        sx, sy = x_cen + CENTER_W, mid_y
        ex, ey = x_dir, cy
        mx     = (sx + ex) / 2
        e.append(
            f'<path d="M{sx:.1f},{sy:.1f} C{mx:.1f},{sy:.1f} {mx:.1f},{ey:.1f} {ex:.1f},{ey:.1f}" '
            f'stroke="{col}" stroke-width="2.5" fill="none" opacity="0.9"/>'
        )

        # Блок направления — кликабельная группа
        e.append(f'<g class="dir-node" data-dir="{i}">')
        e.append(
            f'<rect x="{x_dir:.1f}" y="{cy - DIR_H/2:.1f}" '
            f'width="{DIR_W}" height="{DIR_H}" rx="8" fill="{col}" filter="url(#sh)"/>'
        )
        e.append(svg_text(x_dir + DIR_W / 2, cy, d['name'], size=12, max_chars=18))
        if has_items:
            # Индикатор свернуть/развернуть (▼ = открыто, ▶ = закрыто)
            e.append(
                f'<text id="ind-{i}" x="{x_dir + DIR_W - 10:.1f}" y="{cy:.1f}" '
                f'font-size="9" fill="rgba(255,255,255,0.75)" '
                f'dominant-baseline="central" text-anchor="middle">&#9660;</text>'
            )
        e.append('</g>')

        # Подпункты и линия сходимости — в группе, которую можно скрыть
        if has_items:
            e.append(f'<g id="items-{i}">')

            ni     = len(d['items'])
            tot_ih = ni * ITEM_H + (ni - 1) * ITEM_GAP
            it_top = cy - tot_ih / 2.0

            for j, item in enumerate(d['items']):
                iy  = it_top + j * (ITEM_H + ITEM_GAP)
                icy = iy + ITEM_H / 2.0

                e.append(
                    f'<line x1="{x_dir + DIR_W:.1f}" y1="{cy:.1f}" '
                    f'x2="{x_itm + 8:.1f}" y2="{icy:.1f}" '
                    f'stroke="{col}" stroke-width="1.5" opacity="0.5"/>'
                )
                e.append(
                    f'<rect x="{x_itm:.1f}" y="{iy:.1f}" '
                    f'width="{ITEMS_W - 12}" height="{ITEM_H - 2}" '
                    f'rx="5" fill="{col}" opacity="0.13"/>'
                )
                e.append(
                    f'<circle cx="{x_itm + 9:.1f}" cy="{icy:.1f}" '
                    f'r="3.5" fill="{col}"/>'
                )
                e.append(
                    f'<text x="{x_itm + 20:.1f}" y="{icy:.1f}" '
                    f'font-size="11" fill="#2D3748" '
                    f'dominant-baseline="central">{esc(item["title"])}</text>'
                )
                if item.get('subprocess'):
                    e.append(
                        f'<text x="{x_itm + ITEMS_W - 15:.1f}" y="{icy:.1f}" '
                        f'font-size="8" fill="{col}" opacity="0.85" '
                        f'dominant-baseline="central" text-anchor="end" '
                        f'font-style="italic">[sub]</text>'
                    )

            # Линия сходимости: зона подпунктов → B
            sx2 = x_itm + ITEMS_W - 8
            sy2 = cy
            ex2 = x_B
            ey2 = mid_y
            mx2 = (sx2 + ex2) / 2
            e.append(
                f'<path d="M{sx2:.1f},{sy2:.1f} C{mx2:.1f},{sy2:.1f} {mx2:.1f},{ey2:.1f} {ex2:.1f},{ey2:.1f}" '
                f'stroke="{col}" stroke-width="1.5" fill="none" '
                f'opacity="0.35" stroke-dasharray="5,3" marker-end="url(#arr)"/>'
            )

            e.append('</g>')

        else:
            # Нет подпунктов — прямая линия от блока направления к B
            sx2 = x_dir + DIR_W
            sy2 = cy
            ex2 = x_B
            ey2 = mid_y
            mx2 = (sx2 + ex2) / 2
            e.append(
                f'<path d="M{sx2:.1f},{sy2:.1f} C{mx2:.1f},{sy2:.1f} {mx2:.1f},{ey2:.1f} {ex2:.1f},{ey2:.1f}" '
                f'stroke="{col}" stroke-width="1.5" fill="none" '
                f'opacity="0.35" stroke-dasharray="5,3" marker-end="url(#arr)"/>'
            )

    # ── Блок B ────────────────────────────────────────────────────────────────
    e.append(
        f'<rect x="{x_B:.1f}" y="{mid_y - BLOCK_H/2:.1f}" '
        f'width="{BLOCK_W}" height="{BLOCK_H}" rx="10" '
        f'fill="url(#gAB)" filter="url(#sh)"/>'
    )
    e.append(svg_text(x_B + BLOCK_W / 2, mid_y, data['B']))

    e.append('</g>')  # закрываем #viewport

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{svg_w}" height="{svg_h}" '
        f'font-family="\'Segoe UI\', Arial, sans-serif" '
        f'style="cursor:grab;user-select:none;-webkit-user-select:none" '
        f'overflow="visible">\n'
        + '\n'.join(e)
        + '\n</svg>'
    )


# ─── Генерация HTML-обёртки ───────────────────────────────────────────────────

_INTERACT_JS = r"""
(function () {
  var svg = document.querySelector('svg');
  var vp  = document.getElementById('viewport');
  if (!svg || !vp) return;

  var scale = 1, tx = 0, ty = 0;
  var dragging = false, startX = 0, startY = 0;

  function applyTransform() {
    vp.setAttribute('transform',
      'translate(' + tx.toFixed(1) + ',' + ty.toFixed(1) + ') scale(' + scale.toFixed(4) + ')');
  }

  /* Zoom toward cursor position */
  svg.addEventListener('wheel', function (e) {
    e.preventDefault();
    var factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
    var rect   = svg.getBoundingClientRect();
    var mx = e.clientX - rect.left;
    var my = e.clientY - rect.top;
    tx = mx - (mx - tx) * factor;
    ty = my - (my - ty) * factor;
    scale = Math.max(0.1, Math.min(10, scale * factor));
    applyTransform();
  }, { passive: false });

  /* Pan on drag (skip if clicking a direction node) */
  svg.addEventListener('mousedown', function (e) {
    if (e.target.closest && e.target.closest('.dir-node')) return;
    dragging = true;
    startX = e.clientX - tx;
    startY = e.clientY - ty;
    svg.style.cursor = 'grabbing';
    e.preventDefault();
  });
  window.addEventListener('mousemove', function (e) {
    if (!dragging) return;
    tx = e.clientX - startX;
    ty = e.clientY - startY;
    applyTransform();
  });
  window.addEventListener('mouseup', function () {
    dragging = false;
    svg.style.cursor = 'grab';
  });

  /* Collapse / expand direction items on click */
  document.querySelectorAll('.dir-node').forEach(function (g) {
    g.addEventListener('click', function () {
      var i   = g.dataset.dir;
      var grp = document.getElementById('items-' + i);
      if (!grp) return;
      var isHidden = grp.getAttribute('visibility') === 'hidden';
      grp.setAttribute('visibility', isHidden ? 'visible' : 'hidden');
      var ind = document.getElementById('ind-' + i);
      if (ind) ind.textContent = isHidden ? '▼' : '▶';
    });
  });

  /* Control buttons */
  var btnCollapse = document.getElementById('btn-collapse');
  var btnExpand   = document.getElementById('btn-expand');
  var btnReset    = document.getElementById('btn-reset');

  if (btnCollapse) btnCollapse.addEventListener('click', function () {
    document.querySelectorAll('[id^="items-"]').forEach(function (g) {
      g.setAttribute('visibility', 'hidden');
    });
    document.querySelectorAll('[id^="ind-"]').forEach(function (t) {
      t.textContent = '▶';
    });
  });
  if (btnExpand) btnExpand.addEventListener('click', function () {
    document.querySelectorAll('[id^="items-"]').forEach(function (g) {
      g.setAttribute('visibility', 'visible');
    });
    document.querySelectorAll('[id^="ind-"]').forEach(function (t) {
      t.textContent = '▼';
    });
  });
  if (btnReset) btnReset.addEventListener('click', function () {
    scale = 1; tx = 0; ty = 0;
    applyTransform();
  });
})();
"""


def build_html(svg, title):
    """Оборачивает SVG в HTML-документ со стилями и интерактивным JS-слоем."""
    now = datetime.now().strftime('%d.%m.%Y %H:%M')
    return f'''<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title)}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: linear-gradient(135deg, #C3CFE2 0%, #D6E4F0 100%);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 32px 20px;
      font-family: 'Segoe UI', Arial, sans-serif;
    }}
    h1 {{
      color: #2D3748;
      font-size: 20px;
      font-weight: 700;
      letter-spacing: 0.5px;
      margin-bottom: 14px;
      text-shadow: 0 1px 2px rgba(0,0,0,.12);
    }}
    .controls {{
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
    }}
    .controls button {{
      background: #fff;
      border: 1px solid #CBD5E0;
      color: #2D3748;
      padding: 6px 14px;
      border-radius: 8px;
      font-size: 12px;
      font-family: inherit;
      cursor: pointer;
      transition: background 0.15s, border-color 0.15s;
      box-shadow: 0 1px 3px rgba(0,0,0,.08);
    }}
    .controls button:hover {{
      background: #EBF4FF;
      border-color: #90CDF4;
    }}
    .card {{
      background: #ffffff;
      border-radius: 18px;
      padding: 28px 32px;
      box-shadow: 0 8px 32px rgba(0,0,0,.13);
      max-width: 100%;
      overflow: hidden;
    }}
    .dir-node {{ cursor: pointer; }}
    svg {{ display: block; }}
    .hint {{
      margin-top: 10px;
      color: #A0AEC0;
      font-size: 11px;
    }}
    footer {{
      margin-top: 8px;
      color: #718096;
      font-size: 12px;
    }}
  </style>
</head>
<body>
  <h1>{esc(title)}</h1>
  <div class="controls">
    <button id="btn-collapse">&#9654; Свернуть всё</button>
    <button id="btn-expand">&#9660; Развернуть всё</button>
    <button id="btn-reset">&#8859; Сбросить вид</button>
  </div>
  <div class="card">
    {svg}
  </div>
  <p class="hint">Колесо мыши — масштаб &nbsp;·&nbsp; Перетаскивание — перемещение &nbsp;·&nbsp; Клик на ветку — свернуть/развернуть</p>
  <footer>Сгенерировано: {now} &nbsp;·&nbsp; process.txt → diagram.html</footer>
  <script>{_INTERACT_JS}</script>
</body>
</html>'''


# ─── Граф (JSON) ─────────────────────────────────────────────────────────────

def build_graph(data):
    """Строит структурное представление схемы в виде словаря."""
    nodes = [
        {'id': 'A',      'title': data['A'],      'type': 'start'},
        {'id': 'center', 'title': data['center'], 'type': 'decomposition'},
        {'id': 'B',      'title': data['B'],       'type': 'end'},
    ]
    branches = []
    edges = [{'from': 'A', 'to': 'center'}]

    for i, d in enumerate(data['directions'], 1):
        branch_id = f'branch_{i}'
        items = []
        for j, src in enumerate(d['items'], 1):
            items.append({
                'id':        f'{branch_id}_item_{j}',
                'title':     src['title'],
                'type':      'step',
                'input':     src.get('input'),
                'transform': src.get('transform'),
                'output':    src.get('output'),
                'subprocess': build_graph(src['subprocess']) if src.get('subprocess') else None,
            })
        branches.append({
            'id':    branch_id,
            'title': d['name'],
            'type':  'branch',
            'items': items,
        })
        edges.append({'from': 'center', 'to': branch_id})
        if items:
            for item in items:
                edges.append({'from': branch_id,    'to': item['id']})
                edges.append({'from': item['id'],   'to': 'B'})
        else:
            edges.append({'from': branch_id, 'to': 'B'})

    return {
        'meta':     {'title': 'Process diagram', 'version': 1},
        'nodes':    nodes,
        'branches': branches,
        'edges':    edges,
    }


def save_graph_json(graph, path):
    """Сохраняет граф в JSON-файл."""
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=2)


# ─── Точка входа ──────────────────────────────────────────────────────────────

def main():
    src = 'process.txt'
    dst = 'diagram.html'

    if not os.path.exists(src):
        print(f'[!] Файл "{src}" не найден.')
        print('    Создайте его согласно README.md и запустите снова.')
        return

    print(f'[+] Читаем {src} ...')
    data = parse(src)

    # Проверяем обязательные поля
    missing = [k for k in ('A', 'center', 'B') if not data[k]]
    if missing:
        print(f'[!] Не заданы обязательные поля: {", ".join(missing)}')
        print('    Убедитесь, что файл содержит строки: A:, center:, B:')
        return

    print(f'[+] Блок A       : {data["A"]}')
    print(f'[+] Центральный  : {data["center"]}')
    print(f'[+] Блок B       : {data["B"]}')
    print(f'[+] Направлений  : {len(data["directions"])}')
    for d in data['directions']:
        print(f'    · {d["name"]}  ({len(d["items"])} подпункт(-ов))')

    if not data['directions']:
        print('[~] Направления не найдены — схема будет без ветвей.')

    # Строим SVG и HTML
    svg   = build_svg(data)
    title = f'{data["A"]}  →  {data["center"]}  →  {data["B"]}'
    html  = build_html(svg, title)

    with open(dst, 'w', encoding='utf-8') as fh:
        fh.write(html)

    # Строим и сохраняем граф
    graph     = build_graph(data)
    graph_dst = 'graph.json'
    save_graph_json(graph, graph_dst)

    print(f'Generated {dst}')
    print(f'Generated {graph_dst}')
    print('    Откройте diagram.html в браузере (двойной клик или Ctrl+O).')


if __name__ == '__main__':
    main()
