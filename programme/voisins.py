"""Sur un ordinateur partagé, la page locale ne s'ouvre que pour la personne qui a lancé Cryothèque.

127.0.0.1 est commun à tous les comptes ouverts en même temps sur un ordinateur. Sans ce contrôle, un autre compte
pouvait taper l'adresse, lire l'inventaire et le modifier au nom de quelqu'un d'autre. Le système sait à qui appartient
chaque connexion ; dans le doute, ou s'il ne veut pas répondre, elle est acceptée comme avant.
"""
import ctypes
import os
import struct
import sys

PREMIER_COMPTE = {"darwin": 501, "linux": 1000}     # en dessous : le système et ses services (antivirus, filtre du web)
PERSONNE = 0xFFFFFFFE                               # compte « nobody » d'un Mac


def etranger(gestionnaire):
    """Vrai si la connexion reçue par ce gestionnaire vient, à coup sûr, d'un autre compte de cet ordinateur."""
    try:
        client, serveur = gestionnaire.client_address[1], gestionnaire.server.server_port
        if sys.platform == "win32":
            return _autre_seance(_programme_windows(client, serveur))
        if sys.platform == "darwin":
            return _venu_d_ailleurs_mac(client, serveur)
        compte = _proprietaire_linux(client, serveur) if sys.platform == "linux" else None
        return compte is not None and compte != os.getuid() and PREMIER_COMPTE["linux"] <= compte < 65534
    except Exception:       # jamais la cause d'une page qui ne s'ouvre pas
        return False


def _proprietaire_linux(client, serveur, table="/proc/net/tcp"):
    """Compte de la connexion, d'après la table du noyau : « 0100007F:2239 0100007F:C001 01 … uid … »."""
    with open(table, encoding="ascii") as f:
        for ligne in f.readlines()[1:]:
            mots = ligne.split()
            if int(mots[1].rpartition(":")[2], 16) == client and int(mots[2].rpartition(":")[2], 16) == serveur:
                return int(mots[7])
    return None


def _venu_d_ailleurs_mac(client, serveur, systeme=None):
    """macOS ne montre à un programme que les connexions de la même personne : si quelqu'un d'autre a une séance ouverte
    et que l'autre bout de celle-ci reste introuvable, elle vient de cette séance."""
    systeme, moi = systeme or _Mac(), os.getuid()
    comptes = systeme.comptes()
    if not any(PREMIER_COMPTE["darwin"] <= c < PERSONNE and c != moi for c in comptes.values()):
        return False        # le cas presque toujours : deux millisecondes
    ici = False
    for programme, compte in comptes.items():
        if compte == moi:
            for lointain, local in systeme.connexions(programme):
                if (local, lointain) == (client, serveur):
                    return False
                ici = ici or (local, lointain) == (serveur, client)
    return ici              # notre propre bout doit se voir : sinon cette recherche ne prouve rien


class _Mac:
    """Programmes en marche et leurs connexions (libproc, les mêmes appels que « lsof »)."""

    def __init__(self):
        self.lib = ctypes.CDLL(None)
        self.lib.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
        self.lib.proc_pidfdinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]

    def comptes(self):
        """{programme: compte}"""
        liste = (ctypes.c_int * (self.lib.proc_listallpids(None, 0) + 200))()
        fiche, trouves = ctypes.create_string_buffer(64), {}
        for programme in liste[:self.lib.proc_listallpids(liste, ctypes.sizeof(liste))]:
            if self.lib.proc_pidinfo(programme, 13, 0, fiche, 64) == 64:            # struct proc_bsdshortinfo
                trouves[programme] = struct.unpack_from("=I", fiche, 36)[0]
        return trouves

    def connexions(self, programme):
        """[(port lointain, port local)] des connexions TCP d'un programme."""
        place = self.lib.proc_pidinfo(programme, 1, 0, None, 0) + 800
        ouverts, prise = ctypes.create_string_buffer(place), ctypes.create_string_buffer(792)
        for n in range(0, self.lib.proc_pidinfo(programme, 1, 0, ouverts, place), 8):       # struct proc_fdinfo
            numero, genre = struct.unpack_from("=iI", ouverts, n)
            if genre == 2 and self.lib.proc_pidfdinfo(programme, numero, 3, prise, 792) == 792 \
                    and struct.unpack_from("=i", prise, 256)[0] == 2:                       # struct socket_fdinfo, TCP
                yield struct.unpack_from("!H", prise, 264)[0], struct.unpack_from("!H", prise, 268)[0]


def _programme_windows(client, serveur, table=None):
    """Numéro du programme qui a ouvert la connexion (GetExtendedTcpTable, lignes MIB_TCPROW_OWNER_PID)."""
    if table is None:
        appel, taille = ctypes.windll.iphlpapi.GetExtendedTcpTable, ctypes.c_ulong(0)
        appel(None, ctypes.byref(taille), False, 2, 5, 0)       # 2 : IPv4 ; 5 : toutes les connexions et leur programme
        taille = ctypes.c_ulong(taille.value + 65536)
        tampon = ctypes.create_string_buffer(taille.value)
        if appel(tampon, ctypes.byref(taille), False, 2, 5, 0):
            return None
        table = tampon.raw
    for n in range(struct.unpack_from("<I", table)[0]):
        _etat, _ici, depuis, _la, vers, programme = struct.unpack_from("<6I", table, 4 + 24 * n)
        if (_port(depuis), _port(vers)) == (client, serveur):
            return programme
    return None


def _port(brut):
    return (brut & 0xFF) << 8 | brut >> 8 & 0xFF


def _seance(programme):
    seance = ctypes.c_ulong(0)
    return seance.value if ctypes.windll.kernel32.ProcessIdToSessionId(programme, ctypes.byref(seance)) else None


def _autre_seance(programme):
    """Chaque personne connectée a sa séance Windows ; la 0 est celle des services."""
    if not programme:
        return False
    la, ici = _seance(programme), _seance(os.getpid())
    return bool(la and ici and la != ici)
