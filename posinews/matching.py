import re

STOP=set("this that they will have from with into their about under after amid over could more than when what says just first year last some here would other news live updates watch trump donald president report reports against during still".split())
def terms(title):
    return {w for w in re.findall(r"[a-z0-9]{4,}",title.lower()) if w not in STOP}
def compatible(a,b,cos):
    return cos>=.82 or len(a&b)>=2
