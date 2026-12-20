"""Post-hoc breadth diagnostic. Same as lift except width of the receiving set."""
from pathlib import Path
import sys
from generate import s,src
target=Path(sys.argv[1]).resolve()
assert target.name=='solver.js' and src.parent not in target.parents
def patch(x,y):
    global s
    assert s.count(x)==1
    s=s.replace(x,y)
patch("['focus','lift'].includes(problem.mode)","problem.mode==='broad'")
patch("front:kind==='tree'?rank():null","front:kind==='tree'?rank(512):null")
patch("const rank=()=>rows.map","const rank=(width=16)=>rows.map")
patch(".slice(0,16).map(x=>x[1])",".slice(0,width).map(x=>x[1])")
target.write_text(s)
