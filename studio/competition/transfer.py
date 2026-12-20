"""Additional diagnostic for focus. Keep origin-specific prices even if previously seen."""
from pathlib import Path
from generate import s,src
import sys
def patch(a,b):
    global s
    assert s.count(a)==1
    s=s.replace(a,b)
patch(' const dry=new Map()', ' const dry=new Map(),prices=[]')
patch('return {apply,remember,seed,save:', 'return {apply,remember,seed,prices,save:')
patch('  bp.cutValid++','''  bp.cutValid++
  // Even if another origin has sent exactly this function, its value
  // has now been independently earned by the present origin.
  prices.push([o,origin.z,c.constant,Array.from(c.coef),Array.from(c.dual)])
  origin.self[o]=Math.max(origin.self[o],cutAt(c,origin.z))''')
patch('a.core=a.low.slice()','a.core=a.low.slice();a.self=a.low.slice()')
patch('[a.noPrice,a.noLift,a.core]','[a.noPrice,a.noLift,a.core,a.self]')
patch('[row.noPrice,row.noLift,row.core]','[row.noPrice,row.noLift,row.core,row.self]')
patch('a.noPrice[o]=Math.max(a.noPrice[o],v)','a.noPrice[o]=Math.max(a.noPrice[o],v);a.self[o]=Math.max(a.self[o],v)')
patch("['withoutSupport','core']","['withoutSupport','core'],['onlyOrigin','self']")
patch('   bp.near=rows.filter','''   check(bp.withoutPrice<=bp.onlyOrigin+1e-7)
   // Store witnesses under all three views for independent re-minimization.
   bp.priceLog=pool.prices
   bp.witness=rows.map(a=>[a.z,a.noPrice,a.self,a.low])
   bp.near=rows.filter''')
patch("problem.mode==='focus',dry","problem.mode==='transfer',dry")
patch("['focus','lift'].includes(problem.mode)","problem.mode==='transfer'")
# Charge a margin for the large, diagnostic-only payload.
patch("Math.min(250,budget*30)","850")
if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve()
    assert folder.name=='run' and src.parent not in folder.parents
    (folder/'solver.js').write_text(s)
    trial=Path(__file__).with_name('trial.cjs').read_text().replace("'broad'","'transfer'")
    (folder.parent/'trial.cjs').write_text(trial)
