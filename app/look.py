"""The look of the app: one day drawn as a sky, with the price of electricity in it."""

from base64 import b64encode
from datetime import datetime
from html import escape

SKY = [(0, "#0E1F3D"), (5, "#23385F"), (7, "#D98A5F"), (9, "#7FB9D6"), (13, "#BFE3F2"), (16, "#86BCD6"),
       (18, "#D97F55"), (20, "#2C3C66"), (24, "#0E1F3D")]
SUN, NIGHT = "#F5A700", "#23385F"

CSS = """<style>
.block-container{max-width:1160px;padding-top:2.2rem}
[data-testid="stHeader"]{background:transparent}
h1,h2,h3{letter-spacing:-.005em}
.pl-top{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:.2rem 2rem;margin-bottom:.9rem}
.pl-top b{font:700 2.7rem/1 "Barlow Condensed",sans-serif;color:#10233A}
.pl-top span{font-size:1.02rem;color:#3E5368;max-width:36rem}
.pl-sky{position:relative;height:clamp(320px,32vw,400px);border-radius:4px;overflow:hidden;color:#fff}
.pl-sky img{position:absolute;inset:0;width:100%;height:100%}
.pl-sky .say{position:absolute;left:clamp(1rem,2.4vw,1.8rem);top:1.1rem;right:1rem;font-size:1.05rem;line-height:1.35}
.pl-sky .say b{display:block;font:600 clamp(1.7rem,3.9vw,2.9rem)/1.08 "Barlow Condensed",sans-serif;margin:.15rem 0 .3rem}
.pl-sky .h{position:absolute;bottom:.45rem;padding-left:.3rem;font:500 .98rem "Barlow Condensed",sans-serif;text-shadow:0 0 5px #10233A,0 0 2px #10233A}
.pl-facts{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:2px solid #10233A;margin:.2rem 0 .6rem}
.pl-facts div{padding:.7rem 0 .6rem;font-size:.92rem;color:#3E5368}
.pl-facts b{display:block;font:600 1.55rem/1.1 "Barlow Condensed",sans-serif;color:#10233A;font-variant-numeric:tabular-nums}
[data-testid="stTabs"] [role="tab"] p{font:600 1.18rem "Barlow Condensed",sans-serif}
.pl-months{display:grid;grid-template-columns:repeat(12,1fr);gap:3px;margin:.6rem 0 .4rem}
.pl-months div{padding:.6rem .2rem .55rem;text-align:center;font-size:.86rem;line-height:1.25}
.pl-months .sun{background:#FBD981;color:#10233A}.pl-months .moon{background:#23385F;color:#fff}
.pl-months b{display:block;font:600 1.15rem "Barlow Condensed",sans-serif}
.pl-months img{width:26px;height:26px;display:block;margin:.35rem auto}
.pl-rules{margin:.9rem 0 1.3rem}
.pl-rules .r{display:grid;grid-template-columns:9.5rem 1fr 9.5rem;align-items:center;gap:.8rem;margin:.35rem 0}
.pl-rules .t{height:28px;background:#E3EFF4}
.pl-rules .f{height:100%;background:#9DB4C2}.pl-rules .best .f{background:#F5A700}
.pl-rules .v{font-variant-numeric:tabular-nums;color:#3E5368}.pl-rules .v b{font:600 1.3rem "Barlow Condensed",sans-serif;color:#10233A;margin-right:.35rem}
.pl-fuses{width:100%;border-collapse:collapse;font-size:1rem;margin:.6rem 0}
.pl-fuses th{font-weight:500;color:#3E5368;text-align:left;padding:.3rem .5rem .3rem 0;border-bottom:2px solid #10233A}
.pl-fuses td{padding:.42rem .5rem .42rem 0;border-bottom:1px solid #C9DBE4;vertical-align:middle}
.pl-fuses td:nth-child(2),.pl-fuses td:nth-child(3){white-space:nowrap;width:8.5rem}
.pl-fuses i{display:inline-block;width:13px;height:22px;margin-right:4px;border:1.5px solid #8CA3B1;background:transparent}
.pl-fuses i.on{background:#0B6E8A;border-color:#0B6E8A}
.pl-fuses small{color:#3E5368;font-size:.88rem}
.pl-ledger{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;margin:.5rem 0}
.pl-ledger th{font-weight:500;color:#3E5368;text-align:left;padding:.35rem .6rem .35rem 0;border-bottom:2px solid #10233A}
.pl-ledger td{padding:.45rem .6rem .45rem 0;border-bottom:1px solid #C9DBE4}
.pl-ledger s{color:#A5402A}.pl-ledger b{font-weight:600}
.pl-card i{display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px solid #0B6E8A;margin-right:.5rem}.pl-card i.on{background:#0B6E8A}
.pl-src{display:flex;flex-wrap:wrap;gap:.2rem 1.6rem;font-size:.92rem;color:#3E5368}
.pl-src i{display:inline-block;width:9px;height:9px;margin-right:.45rem;background:#0B8A7A}.pl-src i.off{background:#A5402A;transform:rotate(45deg)}
@media(max-width:700px){.pl-facts{grid-template-columns:1fr 1fr}.pl-months{grid-template-columns:repeat(6,1fr)}
 .pl-rules .r{grid-template-columns:1fr auto;gap:.1rem .6rem}.pl-rules .t{grid-column:1/3;grid-row:2;height:16px}
 .pl-fuses .by{display:none}.pl-fuses td:nth-child(2),.pl-fuses td:nth-child(3){width:auto}
 .pl-fuses i{width:7px;margin-right:2px}.pl-top b{font-size:2.2rem}.pl-sky .odd{display:none}.pl-sky{height:430px}.pl-sky .say{font-size:.98rem}.pl-ledger{font-size:.88rem}}
</style>"""

def image(svg: str) -> str:
    """Streamlit removes inline SVG, so pictures travel as image data."""
    return f'<img alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


SUN_ICON = image('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="5" fill="#10233A"/><g stroke="#10233A" stroke-width="2">'
            '<path d="M12 1v4M12 19v4M1 12h4M19 12h4M4.2 4.2l2.8 2.8M17 17l2.8 2.8M4.2 19.8L7 17M17 7l2.8-2.8"/></g></svg>')
MOON_ICON = image('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M20 14.5A9 9 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z" fill="#fff"/></svg>')


def clock(hour: int) -> str:
    return f"{hour % 24}:00"


def hero(prices, hours, day: str) -> str:
    """One day as a sky from midnight to midnight, with the price as a line of light."""
    w, h, top, base = 1200, 400, 165, 345
    n = len(prices)
    low, high = min(0, min(prices)), max(prices)
    x = lambda i: i * w / n  # noqa: E731
    y = lambda p: base - (p - low) / ((high - low) or 1) * (base - top)  # noqa: E731
    blocks = [sum(prices[i:i + 4]) / 4 for i in range(n - 3)]
    start = blocks.index(min(blocks))
    steps = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(p):.1f} L{x(i + 1):.1f},{y(p):.1f}" for i, p in enumerate(prices))
    stops = "".join(f'<stop offset="{hour / 24:.3f}" stop-color="{c}"/>' for hour, c in SKY)
    line = 'fill="none" stroke-linejoin="round" vector-effect="non-scaling-stroke"'
    picture = image(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" preserveAspectRatio="none"><defs><linearGradient id="s">{stops}'
        '</linearGradient><linearGradient id="d" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0A1830" stop-opacity=".82"/>'
        '<stop offset=".55" stop-color="#0A1830" stop-opacity=".6"/><stop offset="1" stop-color="#0A1830" stop-opacity="0"/></linearGradient></defs>'
        f'<rect width="{w}" height="{h}" fill="url(#s)"/>'
        f'<rect x="{x(start):.1f}" y="{top - 10}" width="{4 * w / n:.1f}" height="{h}" fill="{SUN}" fill-opacity=".7"/>'
        f'<rect width="{w}" height="230" fill="url(#d)"/>'
        f'<path d="{steps}" stroke="#10233A" stroke-opacity=".5" stroke-width="7" {line}/>'
        f'<path d="{steps}" stroke="#fff" stroke-width="3" {line}/></svg>')
    ticks = "".join(f'<span class="h{" odd" if hr % 6 else ""}" style="left:{100 * i / n:.2f}%">{clock(hr)}</span>'
                    for i, hr in enumerate(hours) if hr % 3 == 0)
    return (f'<div class="pl-sky">{picture}<div class="say">{escape(day)}<b>Cheapest four hours: {clock(hours[start])} to '
            f'{clock(hours[start + 3] + 1)}</b>{blocks[start]:.0f} € per MWh on the market. The whole day costs {sum(prices) / n:.0f} € on average, '
            f'the most expensive hour {max(prices):.0f} €.</div>{ticks}</div>')


def facts(pairs):
    return '<div class="pl-facts">' + "".join(f"<div><b>{escape(v)}</b>{escape(k)}</div>" for k, v in pairs) + "</div>"


def months(rows):
    """rows: (month name, rule, price)"""
    return '<div class="pl-months">' + "".join(
        f'<div class="{"sun" if rule == "midday" else "moon"}"><b>{m}</b>{SUN_ICON if rule == "midday" else MOON_ICON}'
        f'{"11:00" if rule == "midday" else "2:00"}<br>{price:.0f} €</div>' for m, rule, price in rows) + "</div>"


def rules(rows):
    """rows: (name, share of the possible saving, price, is the winner)"""
    return '<div class="pl-rules">' + "".join(
        f'<div class="r{" best" if best else ""}"><div>{escape(n)}</div><div class="t"><div class="f" style="width:{share * 100:.1f}%"></div></div>'
        f'<div class="v"><b>{share:.0%}</b>{price:.0f} € per MWh</div></div>' for n, share, price, best in rows) + "</div>"


def fuses(rows):
    """rows: (fault, standard results, all results, noticed by)"""
    def row(results):
        return "".join(f'<i class="{"on" if r else ""}"></i>' for r in results)
    body = "".join(
        f'<tr><td>{escape(f)}</td><td aria-label="{sum(a)} of {len(a)}">{row(a)}</td><td aria-label="{sum(b)} of {len(b)}">{row(b)}</td>'
        f'<td class="by"><small>{escape(who)}</small></td></tr>' for f, a, b, who in rows)
    return ('<table class="pl-fuses"><tr><th>What I broke, six times each</th><th>Standard tests</th><th>All tests</th>'
            f'<th class="by">Noticed by</th></tr>{body}</table>')


def sources(rows):
    """rows: (name, answered at the last try, time of the last answer)"""
    return '<div class="pl-src">' + "".join(
        f'<span><i class="{"ok" if ok else "off"}"></i>{escape(name)}: ' + (
            f"answered on {pd_time(when)}" if ok else f"no answer at the last try, newest data from {pd_time(when) if when else 'the first load'}")
        + "</span>" for name, ok, when in rows) + "</div>"


def pd_time(iso: str) -> str:
    return f"{datetime.fromisoformat(iso):%d %b, %H:%M} UTC"


def scorecard(rows):
    """rows: (day, planned start, best start, price of the plan, of the timer, best price, saved before)"""
    return ('<table class="pl-ledger pl-card"><tr><th>Day</th><th>Planned</th><th>Really cheapest</th><th>Plan</th><th>Timer</th><th>Best</th></tr>'
            + "".join(f'<tr><td><i class="{"on" if real else ""}"></i>{day}</td><td>{plan}</td><td>{best}</td><td><b>{p:.0f}</b></td><td>{t:.0f}</td><td>{b:.0f}</td></tr>'
                      for day, plan, best, p, t, b, real in rows) + "</table>")


def corrections(rows):
    """rows: (series, hour, old, new, noticed)"""
    return ('<table class="pl-ledger"><tr><th>Series</th><th>Hour (UTC)</th><th>First published, MWh</th><th>Corrected to</th><th>Noticed</th></tr>'
            + "".join(f"<tr><td>{escape(s)}</td><td>{h}</td><td><s>{old:,.0f}</s></td><td><b>{new:,.0f}</b></td><td>{seen}</td></tr>"
                      for s, h, old, new, seen in rows) + "</table>")
