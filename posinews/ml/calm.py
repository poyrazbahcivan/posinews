"""Conservative copy editing. Never generate a fact or remove an attribution."""
import re
import numpy as np

PREFIX = re.compile(r'^(?:BREAKING(?: NEWS)?|WATCH|MUST WATCH|JUST IN|EXCLUSIVE|ICYMI|WOW|SHOCKING|VIDEO|PHOTOS?)\s*[:|!\-]+\s*',re.I)
VERB = re.compile(r'\b(slams|blasts|slammed|blasted)\b(?= (?:[A-Z]|the |a ))')
def candidate(title):
    text=PREFIX.sub('',title).rstrip('!')
    if not re.search(r'["“”‘’\'«»]',text):
        text=VERB.sub(lambda m:'criticized' if m[0].endswith('ed') else 'criticizes',text)
    return text if len(text)>=12 and text!=title else None

class Calm:
    def __init__(self,analyzer):
        self.analyzer=analyzer
    def rewrite(self,title,summary=''):
        alt=candidate(title)
        if not alt:return None
        x,(a,b)=self.analyzer.analyze([title,alt])
        if float(x[0]@x[1])<.8 or b.loaded+b.clickbait>=a.loaded+a.clickbait:return None
        return alt
