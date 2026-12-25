"""Quand une recherche ne trouve rien : les demandes voisines qui, elles, trouvent quelque chose."""
import difflib

from . import recherche
from .lecture import normaliser

# Mots courants du laboratoire : français, anglais, allemand, espagnol, chinois, coréen. Une équipe mélange souvent
# deux langues ; « souris » doit mener à la boîte « Mouse liver ». Sans accents ni majuscules, comme la recherche.
VOCABULAIRE = [tuple(ligne.split("|")) for ligne in """
souris|mouse|maus|raton|小鼠|마우스
humain|human|mensch|humano|人|인간
lapin|rabbit|kaninchen|conejo|兔|토끼
porc|pig|schwein|cerdo|猪|돼지
poisson-zebre|zebrafish|zebrafisch|pez cebra|斑马鱼|제브라피시
drosophile|drosophila|drosophila|drosophila|果蝇|초파리
levure|yeast|hefe|levadura|酵母|효모
bacterie|bacteria|bakterien|bacteria|细菌|세균
femelle|female|weiblich|hembra|雌|암컷
cerveau|brain|gehirn|cerebro|脑|뇌
hippocampe|hippocampus|hippocampus|hipocampo|海马|해마
cervelet|cerebellum|kleinhirn|cerebelo|小脑|소뇌
foie|liver|leber|higado|肝|간
rein|kidney|niere|rinon|肾|신장
coeur|heart|herz|corazon|心脏|심장
rate|spleen|milz|bazo|脾|비장
poumon|lung|lunge|pulmon|肺|폐
sang|blood|blut|sangre|血|혈액
moelle|marrow|knochenmark|medula|骨髓|골수
os|bone|knochen|hueso|骨|뼈
peau|skin|haut|piel|皮肤|피부
muscle|muscle|muskel|musculo|肌肉|근육
intestin|intestine|darm|intestino|肠|창자
estomac|stomach|magen|estomago|胃|위장
tumeur|tumor|tumor|tumor|肿瘤|종양
cellule|cell|zelle|celula|细胞|세포
tissu|tissue|gewebe|tejido|组织|조직
coupe|section|schnitt|corte|切片|절편
lame|slide|objekttrager|portaobjetos|载玻片|슬라이드
anticorps|antibody|antikorper|anticuerpo|抗体|항체
amorce|primer|primer|cebador|引物|프라이머
plasmide|plasmid|plasmid|plasmido|质粒|플라스미드
proteine|protein|protein|proteina|蛋白|단백질
lysat|lysate|lysat|lisado|裂解|용해
adn|dna|dna|adn|dna|dna
arn|rna|rna|arn|rna|rna
enzyme|enzyme|enzym|enzima|酶|효소
tampon|buffer|puffer|tampon|缓冲液|완충액
milieu|medium|medium|medio|培养基|배지
temoin|control|kontrolle|control|对照|대조
embryon|embryo|embryo|embrion|胚胎|배아
urine|urine|urin|orina|尿|소변
selles|stool|stuhl|heces|粪便|대변
surnageant|supernatant|uberstand|sobrenadante|上清|상청액
culot|pellet|pellet|sedimento|沉淀|침전물
souche|strain|stamm|cepa|菌株|균주
sonde|probe|sonde|sonda|探针|프로브
vaccin|vaccine|impfstoff|vacuna|疫苗|백신
""".strip().splitlines()]
TROP_COURTS = {"os"}        # se trouveraient à l'intérieur d'autres mots
VIDES = set("de du des d la le les l un une et a au aux of the and in von der die das und del el los las y".split())


def _groupe(mot):
    """Le même mot dans les six langues ; un pluriel ou une petite faute suffit à le reconnaître."""
    for groupe in VOCABULAIRE:
        if mot in groupe:
            return groupe
    if len(mot) < 5 or any(c.isdigit() for c in mot):
        return None
    proche = difflib.get_close_matches(mot, [m for g in VOCABULAIRE for m in g if len(m) > 3], n=1, cutoff=0.82)
    return next(g for g in VOCABULAIRE if proche[0] in g) if proche else None


def autres_langues(texte):
    """« souris foie » → « mouse liver », « maus leber »… Les mots inconnus restent tels quels."""
    mots = texte.split()
    groupes = [None if m[0] in "@#-" or ":" in m or "*" in m else _groupe(normaliser(m)) for m in mots]
    demandes = []
    for langue in range(6):
        traduits = [g[langue] if g and g[langue] not in TROP_COURTS else m for m, g in zip(mots, groupes)]
        demande = " ".join(traduits)
        if [normaliser(m) for m in traduits] != [normaliser(m) for m in mots] and demande not in demandes:
            demandes.append(demande)
    return demandes


def pistes(inv, texte, mode="et", inclure_anciens=False, memoire=None):
    """[{demande, raison, boites, tubes}] ; raison : « langue », « sans » (un mot de moins) ou « anciens »."""
    texte = " ".join(str(texte or "").split())
    if not texte:
        return []
    memoire = {} if memoire is None else memoire

    def essai(demande, raison, anciens=inclure_anciens, **plus):
        boites, tubes = recherche.chercher(inv, demande, mode=mode, inclure_anciens=anciens, memoire=memoire)
        return [dict(demande=demande, raison=raison, boites=len(boites), tubes=len(tubes), **plus)] if boites or tubes else []

    trouvees = [] if inclure_anciens else essai(texte, "anciens", True)
    mots = [m for m in texte.split() if normaliser(m) not in VIDES] or texte.split()     # « foie de souris »
    if len(mots) < len(texte.split()):
        texte = " ".join(mots)
        trouvees += essai(texte, "sans")
    lues = [t for t, _mots in memoire.get("textes", {}).values()]       # déjà en mémoire après la première recherche
    for demande in autres_langues(texte):
        if not lues or all(any(normaliser(m) in t for t in lues) for m in demande.split() if m[0] not in "@#-" and ":" not in m and "*" not in m):
            trouvees += essai(demande, "langue")
    if len(mots) > 1:
        sans = [p for i, mot in enumerate(mots) for p in essai(" ".join(mots[:i] + mots[i + 1:]), "sans", mot=mot)]
        if not sans and len(mots) > 2:
            sans = [p for mot in mots for p in essai(mot, "sans")]
        trouvees += sorted(sans, key=lambda p: p["boites"] + p["tubes"])[:3]        # la plus précise d'abord
    return trouvees[:5]
