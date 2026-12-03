"""Apply the survey, registration and home footer update to the live build."""

import html as markup
import os
import pathlib
import re
import shutil
import sys


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected active build at marker: {old[:75]}')
    return text.replace(old, new, 1)


def patch_survey(source):
    draft = '''
const draftKey=()=>{
  const token=localStorage.getItem("token")||"";
  let fingerprint=2166136261;
  for(const char of token) fingerprint=Math.imul(fingerprint^char.charCodeAt(0),16777619);
  return "sirius-survey-draft:"+(fingerprint>>>0).toString(16);
};
const saveDraft=()=>{
  try{
    sessionStorage.setItem(draftKey(),JSON.stringify({
      current:o.value[a.value]?.id, answers:Object.fromEntries(o.value.map((question,index)=>[question.id,u.value[index]]))
    }));
  }catch{}
};
const restoreDraft=()=>{
  let draft;
  try{draft=JSON.parse(sessionStorage.getItem(draftKey())||"null")}catch{}
  u.value=o.value.map(question=>{
    const answer=draft?.answers?.[question.id];
    return Number.isInteger(answer)&&answer>=1&&answer<=5?answer:null;
  });
  const index=o.value.findIndex(question=>question.id===draft?.current);
  a.value=index<0?0:index;
};
'''
    source = replace_once(source, 'u.value=new Array(o.value.length).fill(null),o.value}catch', 'restoreDraft(),o.value}catch')
    source = replace_once(source, 'a.value<o.value.length-1&&a.value++', 'a.value<o.value.length-1&&a.value++,saveDraft()')
    source = replace_once(source, 'a.value>0&&a.value--', 'a.value>0&&a.value--,saveDraft()')
    source = replace_once(source, 'Q=s=>{u.value[a.value]=s}', 'Q=s=>{u.value[a.value]=s;saveDraft()}')
    source = replace_once(source, '_=g(!1);return{questions:o', '_=g(!1);'+draft+'return{questions:o')
    begin = source.index('finishSurvey:async()=>{')
    end = source.index(',resetSurvey:', begin)
    source = source[:begin] + '''finishSurvey:async()=>{
        if(m.value)return;
        m.value=true;_.value=true;v.value="Рассчитываем профиль…";d.value=null;saveDraft();
        try{
            const answers=o.value.map((question,index)=>({question_id:question.id,answer_value:u.value[index]}));
            const response=await P.submitSurvey(answers);
            if(!response.risk_profile)throw new Error("Сервер не вернул результат анкеты.");
            localStorage.setItem("riskProfile",JSON.stringify(response.risk_profile));
            c.value=true;
            await n.push("/results");
            try{sessionStorage.removeItem(draftKey())}catch{}
            return response;
        }catch(error){
            const message=error.response?.data?.error||error.response?.data?.detail;
            d.value=(typeof message==="string"?message:"Не удалось получить результат.")+" Ответы сохранены в этой вкладке. Попробуйте снова.";
        }finally{m.value=false;_.value=false;v.value=null}
    }''' + source[end:]
    return replace_once(source, 'I=async()=>(n.resetSurvey(),await n.fetchQuestions())', '''I=async()=>{
      const retry=Boolean(n.error)&&n.answers.length>0&&n.answers.every(Number.isInteger);
      n.resetSurvey();
      await n.fetchQuestions();
      if(retry&&n.answers.length&&n.answers.every(Number.isInteger))await n.finishSurvey();
    }''')


def prepare(site, backend, output, release):
    html = (site / 'index.html').read_text(encoding='utf-8')
    entry, = re.findall(r'<script type="module" crossorigin src="/assets/([^/"\s]+\.js)"></script>', html)
    assets = site / 'assets'
    entry_source = (assets / entry).read_text(encoding='utf-8')
    survey, = set(re.findall(r'\./(SurveyView-[\w-]+\.js)', entry_source))
    entry_source = replace_once(entry_source, 'placeholder:"например, admin или ivan"', 'placeholder:"Имя пользователя"')
    survey_source = patch_survey((assets / survey).read_text(encoding='utf-8'))
    index = replace_once(html, f'/assets/{entry}', f'/assets/{release}/{entry}')
    credit = ''.join(
        f'<meta name="sirius-credit-{field}" content="{markup.escape(os.environ[key], quote=True)}">\n'
        for field, key in [('name', 'SIRIUS_CREDIT_NAME'), ('email', 'SIRIUS_CREDIT_EMAIL')]
        if os.environ.get(key)
    )
    index = replace_once(index, '</head>', credit + '</head>')
    index = replace_once(index, '</body>', f'<script defer src="/assets/{release}/home-credit.js"></script>\n</body>')
    destination = output / release
    destination.mkdir()
    for asset in assets.iterdir():
        if asset.is_file():
            shutil.copyfile(asset, destination / asset.name)
    (destination / entry).write_text(entry_source, encoding='utf-8')
    (destination / survey).write_text(survey_source, encoding='utf-8')
    shutil.copyfile(pathlib.Path(__file__).with_name('home-credit.js'), destination / 'home-credit.js')
    (output / 'index.html').write_text(index, encoding='utf-8')

    code = backend.read_text(encoding='utf-8')
    code = replace_once(code, 'max_retries: int = 3', 'max_retries: int = 1')
    code = replace_once(code, 'json=payload, timeout=60)', 'json=payload, timeout=(3, 8))')
    code = replace_once(code, '{str(e)}', '{type(e).__name__}')
    (output / 'risk_calculator.py').write_text(code, encoding='utf-8')
    print(f'Prepared {entry} and {survey}')


if __name__ == '__main__':
    site, backend, output, release = sys.argv[1:]
    if not re.fullmatch(r'hotfix-[a-f0-9]{7,40}', release):
        raise ValueError('Invalid release identifier')
    prepare(pathlib.Path(site), pathlib.Path(backend), pathlib.Path(output), release)
