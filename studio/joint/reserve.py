"""Freeze the follow-up after the short-budget diagnostic. Keep every first-stage arm unchanged."""
from pathlib import Path
here=Path(__file__).resolve().parent
s=(here.parents[1]/'docs/map/joint_solver.js').read_text()
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit("['deficit','joint','staticJ'].includes(problem.mode)","['deficit','joint','staticJ','reserve'].includes(problem.mode)")
edit("const lifted=mode==='joint'||mode==='staticJ'","const lifted=mode==='joint'||mode==='reserve'||mode==='staticJ'")
edit("const policy=problem.mode==='joint',advanced=","const policy=problem.mode==='joint'||problem.mode==='reserve',advanced=")
edit("  const cadence=policy&&budget<=15?9:","""  // Two 30-scenario deployments occupy 60 dispatches. Reserve at least
  // 24 other dispatch opportunities before another pair, even if flow flips.
  // The first pair can start at the same time as in joint.
  const cadence=problem.mode==='reserve'&&lastBuild>0?39:policy&&budget<=15?9:""")
edit("new Worker('joint_solver.js?v=joint1')","new Worker('reserve.js?v=hold1')")
if __name__=='__main__': (here/'reserve.js').write_text(s)
