"""Prepare a release of the deployed chart with one marker for each phase card."""

import pathlib
import re
import shutil
import sys


def prepare(site, output, release):
    html = (site / 'index.html').read_text(encoding='utf-8')
    relative, = re.findall(r'<script type="module" crossorigin src="/assets/([^"\s]+\.js)"></script>', html)
    main = site / 'assets' / relative
    name, = set(re.findall(r'import\("\./(HomeView-[\w-]+\.js)"\)', main.read_text(encoding='utf-8')))
    home = (main.parent / name).read_text(encoding='utf-8')
    start = home.index('h=()=>{const y=[];return o.value&&y.push({name:"Пик FOMO"')
    end = home.index(',d=()=>{if(!i)return;', start)
    assert home[start:end].count('phaseIndex:') == 8
    builder = '''h=()=>{
      const levels=[1576.1,1440.2,741,666.8,1036.2];
      return e.phases.flatMap((phase,index)=>{
        const crowd=phase.type==="crowd";
        if(crowd?!o.value:!s.value)return [];
        const active=e.activePhase===index;
        return [{name:phase.shortTitle,phaseIndex:index,coord:[c[index],levels[index]],
          symbol:crowd?"circle":"roundRect",symbolOffset:[0,index===2||index===3?14:-14],
          symbolSize:active?25:20,itemStyle:{color:crowd?"#a91941":"#086447",borderColor:"#fff",borderWidth:2},
          label:{show:true,formatter:String(index+1),color:"#fff",fontSize:11,fontWeight:700}}];
      });
    }'''
    home = home[:start] + builder + home[end:]
    home = home.replace('Ноябрь 2008 г. — Крах Lehman Brothers и шок', 'Ноябрь 2008 г. — Паника после банкротства Lehman Brothers').replace('Крах Lehman', 'После банкротства Lehman')
    dest = output / release
    shutil.copytree(main.parent, dest)
    (dest / name).write_text(home, encoding='utf-8')
    (output / 'index.html').write_text(html.replace('/assets/'+relative, '/assets/'+release+'/'+main.name, 1), encoding='utf-8')
    print(name)


if __name__ == '__main__':
    site, output, release = sys.argv[1:]
    if not re.fullmatch(r'cycle-[a-f0-9]{7,40}', release):
        raise ValueError('Invalid release identifier')
    prepare(pathlib.Path(site), pathlib.Path(output), release)

