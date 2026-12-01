"""Génère les kits de test rock et DJ. Usage : python3 examples/rigs/make_rigs.py examples/rigs

Les fichiers produits sont ensuite ouverts dans QLC+ 5 (`qlcplus5 -o <fichier> -w`) puis
réenregistrés avec ⌘S, pour que les .qxw versionnés soient la sortie du writer de QLC+.
"""
import sys
from xml.sax.saxutils import escape

def fixture(fid, man, model, mode, name, addr, ch):
    return (f"  <Fixture><Manufacturer>{escape(man)}</Manufacturer><Model>{escape(model)}</Model>"
            f"<Mode>{escape(mode)}</Mode><ID>{fid}</ID><Name>{escape(name)}</Name>"
            f"<Universe>0</Universe><Address>{addr}</Address><Channels>{ch}</Channels></Fixture>")

def group(gid, name, members, heads=1):
    lines = [f'  <FixtureGroup ID="{gid}">', f"   <Name>{escape(name)}</Name>",
             f'   <Size X="{heads if heads > 1 else len(members)}" Y="{len(members) if heads > 1 else 1}"/>']
    for row, fid in enumerate(members):
        for h in range(heads):
            x, y = (h, row) if heads > 1 else (row, 0)
            lines.append(f'   <Head X="{x}" Y="{y}" Fixture="{fid}">{h}</Head>')
    lines.append("  </FixtureGroup>")
    return "\n".join(lines)

def build(spec, grid):
    fx, grp, mon, fid, addr, gid = [], [], [], 0, 0, 0
    for gname, man, model, mode, ch, heads, positions, *rest in spec:
        xrot = rest[0] if rest else 0  # QLC+ draws fixtures hanging (pointing down) by default
        rot = f' XRot="{xrot}"' if xrot else ""
        members = []
        for i, (x, y, z) in enumerate(positions, 1):
            fx.append(fixture(fid, man, model, mode, f"{gname} {i}", addr, ch))
            mon.append(f'   <FxItem ID="{fid}" XPos="{x}" YPos="{y}" ZPos="{z}"{rot}/>')
            members.append(fid); fid += 1; addr += ch
        grp.append(group(gid, gname, members, heads)); gid += 1
    assert addr <= 512, addr
    w, h, d = grid
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE Workspace>
<Workspace xmlns="http://www.qlcplus.org/Workspace" CurrentWindow="FIXANDFUNC">
 <Creator><Name>Q Light Controller Plus</Name><Version>5.3.1</Version><Author>qlc-show-designer</Author></Creator>
 <Engine>
{chr(10).join(fx)}
{chr(10).join(grp)}
  <Monitor DisplayMode="1" ShowLabels="1">
   <Grid Width="{w}" Height="{h}" Depth="{d}" Units="0" POV="2"/>
{chr(10).join(mon)}
  </Monitor>
 </Engine>
</Workspace>
"""

ROCK = [  # salle ~300 places, scène 10 x 8 m, grill à 5 m
    ("Face", "Cameo", "FLAT PRO 18", "8 Channel", 8, 1, [(3500, 5000, 7500), (6500, 5000, 7500)], -45),
    ("Contres", "Chauvet", "COLORdash Par-Quad 18", "6 Channel", 6, 1,
     [(1000 + i * 1600, 5000, 1000) for i in range(6)], 25),
    ("Lyres", "Cameo", "Auro Spot 200", "13 Channel", 13, 1, [(2000 + i * 2000, 5000, 1600) for i in range(4)]),
    ("Blinders", "Stairville", "LED Blinder 2 COB 2x65W", "3 Channel", 3, 1, [(2500, 4500, 800), (7500, 4500, 800)], 90),
    ("Strobe", "Eurolite", "DMX Superstrobe 2700", "Normal", 2, 1, [(5000, 5500, 1000)], 90),
]
DJ = [  # club / DJ, scène 12 x 6 m, grill à 4,5 m
    ("Lyres beam", "Stairville", "Beam Moving Head B5R", "16-channel", 16, 1,
     [(1000 + i * 2000, 4500, 1000) for i in range(6)]),
    ("Barres pixel", "Cameo", "CLPIXBAR200PRO", "38-CH", 38, 12, [(2500 + i * 2300, 1200, 600) for i in range(4)]),
    ("Uplights", "Generic", "Generic RGBW", "RGBW Dimmer", 5, 1, [(1000 + i * 2000, 0, 1500) for i in range(6)], 180),
    ("Strobes", "Eurolite", "DMX Superstrobe 2700", "Normal", 2, 1, [(4000, 4500, 800), (8000, 4500, 800)], 90),
    ("Face", "Cameo", "FLAT PRO 18", "8 Channel", 8, 1, [(4500, 4500, 5500), (7500, 4500, 5500)], -45),
]
open(sys.argv[1] + "/rock.qxw", "w").write(build(ROCK, (10, 6, 8)))
open(sys.argv[1] + "/dj.qxw", "w").write(build(DJ, (12, 5, 6)))
print("ok")
