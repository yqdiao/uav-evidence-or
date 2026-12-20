"""Generate reversible additions for the frozen manuscript. Do not overwrite unrelated edits."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
root=here.parents[1]/'manuscript'
dest=Path(sys.argv[1])
dest.mkdir(exist_ok=True,parents=True)
def patch(file,add,title,anchor=None):
    f=root/file
    old=f.read_text()
    openmark='% BEGIN '+title+'\n'
    endmark='% END '+title+'\n'
    if openmark in old:
        a=old.index(openmark)
        b=old.index(endmark,a)+len(endmark)
        old=old[:a].rstrip('\n')+'\n'+(('\n'+old[b:].lstrip('\n')) if old[b:].strip() else '')
    assert not endmark in old
    patch=openmark+add.strip()+'\n'+endmark
    (dest/(title+'.txt')).write_text(patch)
    if anchor:
        assert old.count(anchor)==1
        new=old.replace(anchor,patch+'\n'+anchor)
    else:
        new=old.rstrip('\n')+'\n\n'+patch
    f.write_text(new)
    print(file,len(new),sum(1 for _ in new.splitlines()))
patch('sections/05_lbbd_algorithm.tex',(here/'paper_method.tex').read_text()+'\n'+(here/'paper_forest.tex').read_text(),'DEFICIT-METHOD')
if (here/'paper_results.tex').exists():
    patch('sections/06_experiments.tex',(here/'paper_results.tex').read_text(),'DEFICIT-RESULTS',r'\subsection{可行性判据与多架次的作用}')
