from engine import config
import urllib.request,json
def check():
    k,m=config()
    if not k:return '未配置'
    try:
        req=urllib.request.Request('https://api.deepseek.com/models',headers={'Authorization':'Bearer '+k})
        with urllib.request.urlopen(req,timeout=12) as r:
            ids=[x['id'] for x in json.load(r)['data']]
        return '鉴权成功，模型可用' if m in ids else '鉴权成功，请核对模型名'
    except Exception as err:return '检查失败 '+str(getattr(err,'code',type(err).__name__))
if __name__=='__main__':print(check())
