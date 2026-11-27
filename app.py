"""
Sonde by QITO — tableau de bord HUD « Arctique (fond bleu) », en lecture seule.

Lit les tables USERS, SESSIONS et DOCLOCK de la base SQL Server de Mercator et les affiche
dans le style HUD A·5b (fond bleu, panneaux clairs, jauges circulaires).

Lancement :      streamlit run app.py
Configuration :  .streamlit/secrets.toml  (mêmes sections [sqlserver] et [mercator] qu'avant)
Dépendances :    streamlit>=1.37  pandas>=2.0  sqlalchemy>=2.0  pyodbc>=5.0
"""

import hashlib
import hmac
import html
import json
import math
import os
import textwrap
import time
import re
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote_plus, unquote_plus

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import sonde_config as SC

# mode DÉMO : fausse base Mercator (sonde_demo.py), aucune connexion SQL Server — fichier MODE_DEMO à côté de app.py
DEMO = (Path(__file__).parent / "MODE_DEMO").exists() or os.environ.get("SONDE_DEMO") == "1"
if DEMO:
    import sonde_demo
    os.environ["TZ"] = "Europe/Brussels"          # heures belges, même sur un serveur en UTC
    try:
        time.tzset()
    except Exception:
        pass
    pyodbc = create_engine = text = None
else:
    import pyodbc
    from sqlalchemy import create_engine, text

st.set_page_config(page_title="Sonde by QITO", page_icon="🔻", layout="wide",
                   initial_sidebar_state="collapsed")

# --------------------------------------------------------------------------- palette Arctique fond bleu

# Style « Duo 1 » : fond béton clair façon plan d'architecte, modules ardoise, accent cuivre
BG, GRID, MARK = "#D6D9DD", "#B8BDC4", "#6E7781"  # fond béton clair, quadrillage 160 px, croix de repérage
HX, HM, HA = "#1F2730", "#5A6470", "#A4561E"  # textes sur le fond (titre, petits textes, accent cuivre foncé)
RL = "#B8BDC4"                             # filets sur le fond
RED = "#C8102E"                            # rouge des hachures
HATCH = f"repeating-linear-gradient(135deg,{RED} 0 2px,transparent 2px 9px)"   # bande d'alerte des modules
HATCH_BOLD = f"repeating-linear-gradient(135deg,{RED} 0 6px,transparent 6px 14px)"  # zones de décor
SF, LN = "#1F2730", "#3A4552"              # modules ardoise
TX, MU = "#E8ECF0", "#9AA5B1"              # textes dans les modules
AC, A2, WA = "#E08A4A", "#C9D1DA", "#FF5A5F"  # accent cuivre, accent 2, alerte (lisible sur ardoise)
TABLE_BG = "#F5F7F9"                       # fond clair derrière les tableaux Streamlit
FH, FB = "'Michroma',sans-serif", "'Rajdhani',sans-serif"
THEMES_UI = {"WORKSPACE": "Workspace", "SONDE": "Ardoise"}     # thèmes de l'application, choisis à la connexion (Workspace par défaut)
THEME_DEFAUT = "WORKSPACE"
THEME_UI = st.session_state.get("theme_ui") if st.session_state.get("theme_ui") in THEMES_UI else THEME_DEFAUT
# bandeau du haut (logo, opérateur, onglets) : ardoise en thème SONDE, blanc en thème Workspace
BSF, BLN, BTX, BMU, BAC = SF, LN, TX, MU, AC
if THEME_UI == "WORKSPACE":        # proposition 5 : contenu blanc et plat, cartes cerclées de gris, accent cuivre, police Roboto
    BG, GRID, MARK = "#F8F9FA", "#EEF0F2", "#DADCE0"
    HX, HM, HA = "#202124", "#5F6368", "#B8642A"
    RL = "#DADCE0"
    SF, LN = "#FFFFFF", "#E8EAED"
    TX, MU = "#202124", "#5F6368"
    AC, A2, WA = "#C8692B", "#3C4043", "#D93025"
    TABLE_BG = "#FFFFFF"
    FH, FB = "'Roboto',sans-serif", "'Roboto',sans-serif"
    BSF, BLN, BTX, BMU = "#FFFFFF", "#DADCE0", "#202124", "#5F6368"    # bandeau blanc lui aussi (plus d'ardoise)
    HATCH = HATCH_BOLD = f"linear-gradient({RED},{RED})"                # plus de bords hachurés : liserés unis
# couleurs écrites en dur dans le HTML des modules (fonds ardoise) → équivalents clairs du thème Workspace
REMAP_WS = {"#262F3A": "#F8F9FA", "#2B3542": "#F1F3F4", "#273140": "#F1F3F4", "#2B3540": "#F1F3F4", "#141A21": "#F1F3F4",
            "#181E25": "#F8F9FA", "#10151A": "#F1F3F4", "#5A6573": "#80868B", "#E8ECF0": "#202124", "#C9742F": "#A85A22"}
QITO_CLAIR = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAQgAAABNCAYAAABaFPqUAAApsElEQVR42u19e5QcV3nn991b1V1d/e6e0Wg0sixHtoKxwYCEN4BZz2BjiI0JGDQmQHgk2YQTJwGWkBB7YUYsSRZwkkOAxLss4JhDCCOWQ+yFYF4zGIzDWiY2RzaJkWNZj5npmenuqu6ud9377R9dbY9lvTzVPdMSfc+pI43U011d93d/97vf4/ch9GhMEbFpAIaI4ep/rxjGDgjphcjYLgJ8HhBdICVtQYTCid4HEYGk9BBZRRIdU1T+CAJ7CBDuF65+YGQEW53XzszM8D179gAASEQkGIzBOMEgIgQAfjw2j1ar53GhXMa43I3ALiOiHUS0hQBKiIgnwqaUMkCGy0A4zxD/DYF+Cozd7zTFT7dtK9RWfSabm5tj4+Pj4mzCJvbg4bP2s0PR+bnedF4qhLhWSnkVATw3mUxmEqoKQggQQkAYhiCEOPlNIoKiKKAoCnDOgYjAtm1CxCcYsh8LEHcrUv1OuawfWXUfvGdEMTXFYO9eedEf3fwCpigfoyAgQIr/LAkJVRVlGP7xz2/98wdhaorR9DQiopiv1N5W3lR8a23FkIwBO9cXsZQAnHMIhfAhyd+5JZdbJiKMM58RMbAONgEA6i3vhSIMrhVCXEMEz08k1EIikQQiCWEYnhE2OedtbCoKIAA4jgOS5DxnfD8B3i0h+NZIoXBwXbDZ5aF0mZWffPjztdr5mqK9ZcWwfl1VlUvT6RT4fgiu64LrONJ1HIqIBKKJx1O8N/i+T77vEwB0fo8lEontmqZtR4Qbm81Wq2ra30Kgvy/m9K+vIii+GhBdGY88ggAAnNEw05KvlAwBELvxEIElEoB2MLzqcxAAgHG8OAHwSj2dBlVR4BdglwfOGbRaNvihpwMATE8DRvP/rLE5NzfXsRjEQrO5SRXsRkR6qxDh5dlcGgJfgOu64HkeeZ4nIZpRamPtlNgMgoCCICAEoAicPJFIbNE07bWc42tNs+lXG/acDMUdx7zW1xDR6hk2+5EgVn1RsbRk7uRJ9d0E9BZdT+VdzwfHtslxHAEAHeuCHc/CpzV12i962gs9z5Ou6xIAAOc8k0ppN0gpb6g1nAdX6q1P1pbnv4iIXmTVACLKroIYWSA9V8gglNF3i71xAklGyIITPAHHkyBsywq7Sez9zBGMMRRSOpKR7AI2w8MrK2NpNX0TSPmb6Yw+4vsB2JYFtaofIgISAYtwxp+Nib0am/gUNjtEQ4yxRDKRuIZp7JoxhMeW663bGuR/BhHNjpXdbWz2BUFEVgMiojh4cGFTcSj/AUT6HT2dSjcaTajXjTCyKliPQM065CKEINM0JRFhOp1+gZpIfZbxre9ZMpp/hohfBgCYJVImjjt3xrSDERjnQIRwHOmt8YEiADKQEk90dEMEDgCEiPwXwILomJU8rkV7oHIgs1nd9l5UlHenda3callQq9UFtgfDCJvYxQP3aqKRUlKz2ZQAAJqm7UiltI9jC25aNqyPzn7r659BRNGv1gSLycyEiLJSN99ZHM7/ayabem8QhularS6EEISICnZj4ZzhhCAiZ4wx27aladQFY/x56ZT+jysN6/8eml957gRiSEQsAs9gnLvkwiJsioWaef0W7Zfuz+SzH5ZClOt1IwyCgBhjfL2xiYjcdV1ZrxshY2x7JqP/3dW/ev09lWr1pRFJYMfaPasJgogURBSHDh0arZn2V3KZ3OcAaEutZoRSys7D37BFiIgMkXHHsWWj0RC6lroul9F/vGw0fg8RJSLSzMwMHyylc2/Mzs4qiCgPHKhkVurN29Ja6k7G2XPqNSMMw7CzaW0wNlHxPE/Wa3WhKspLVTV1z7LZ/PC+yUmGiDJyYp6VRwyM2Dk8urhydVpPf1bTtW1G3RBExBhjfXU27uwQhmEIRVEyuVz20yv11pVmrfI7O3bsMM8GJ9FgPOuNKzxypHJZOpf5QjqjP69WM2SEhb7DJiJCq9USiMiKpfwHr/7s7S/7j49+4jcR8YmuH4d7bUF0zB9EFAvLtZvS6fQ3AWGbUTfCyLTvW7OdMcaFEFSvG2Emm54sDo3+8PH5+YsRUcwSKYOlde6QQ2Wl/oZMIfcDRVWfV63Ww2gh9m1YGBE5EUGtWg81LfWKwlDx3mPHai+PjsPKWUEQq52RSzXzLwrF4qd832eO48h+Y+bTnAOVWq0eqgn10ny2eM/8Uu0/98tEDEbsKFq4sFL7w5Se/koYhlnLskS/WbSnxiZTDMMQiDCWymrfXliq7sE+wCZ7FuQgKzXztnwh9wHTMEMpJTDGzrqEHcaY0mw2BRANpVKpbx6rrFyDA5I4azMiI5+DWFwxbinki5+wbVuGYSjPxkgPY4w7jiPDMEzqmczMfKX29o3GJjvDUJFcXDZuLxVzv1uvmQEAbKijpxsT4bquFEKmdD39T09EJDE7OzsgibNr8ImJiXBhuf7hUin/kUajEUbRUXYWY5OFYUie68l0Jn37RpPE6R4kR0SxuFz/ZKmcf3u1agYAoJ4LyGKMMd/3pBBCy+nprx06VnnZxMRE2E8e5ME4vc9hYbn+/kKh8MFazQyllPxs3rhWYRPDMETP82Qmm7n9aHTcmJ1df5Jgp5uA+aXaLaVy4fdrtXOHHJ5OEr4kolQ2k/nakSNLF0XxaDZYgv07ZjvYrCz/Ri6X+1iz2QwjPwSeQ9hEIQR4niczKf0Lx45VXjYxgeu+gbFTOX2OVFbemMvlPmLUG+fsGZ0xxlzXFYlkciiZ0b6ysEDpVcerwehDh+QEYnh0sfqSlJ7535HP4ZwiB1gVCg2CAAggqWUy+w6vrIwBgFzPDYydJAtNHD26/MvpVOpzrutKISXr5QRQewgACInoyQvafwoikkREvfRJNBuNsJDPPh+48beIKOfm5gZHjT4bnWIt0zTLSS3xJURMBEEAvQyxR7gTEQ7D4671wCZzHEekUqnRBPAvRuUeuF4bmHKiiAURqUu1xh2JRDLbaDQEY4z34MFLAJAAwBOJBCaSSc45B7aqJIsIQEqCMAjA8zwQQghEpF6Yk4wxpVY1wkKx8LbFZePuzcOFfzijRKo2OAi6A5KTvk+bQ4E6f+12mK2Li6nLa/Np1ZuIiOLYUu1/lUu58+u1etiLUOYqbDJVVVkymeScK8DYqmqsDjbDEDzPgzAMJQJIavvtuo1NbhhGODRUvHJhuX7Llk2l/x4dNcR6Z1IyRBTzi7VbhjYVL19Z6f4ERIwLuq4zTUsy23bA8/1F3/cPAsARBFgmxBAIEADSBDTGkZ1PQDuyuVyKMwatVguCIBBREkzXJoMAmG3bkiv8b5aWWrMAUDlVpR0xhoxzRCF4l8q9OXIOkuSJxEm4ygARUVW6WO4tiUCK7uBMVVXsZgiTcw6e56mrnkG4uGy8JV/I31CvGyH2AJsAQMmkxnVdY67rges41TAIDwLAYQBcRKSgjRVMIdAWQtxGJC/MZDJZRVWYbdng+56IshtYF0mcG0ZTaCntg5Va605EfGg9MoGV44Re5LHl5eck1cTNptkS3YwlR9uBTKfTnDEGtm09EnjBVxnwf25CeGDn8FADTqFO9S7D2NZsNS9nANcj8utKpWKx1bLA9/2uWTiIyDzPE6VSsVyt1j6GmPmNUzmFSMpASlknkgSyCwyBRFJKJCmDZxaOkh0C1IlIhGHIuyA9gYhAQJRExvS4mz8RyTAIG4BAT753vPvrGFMuOG3CaDabQ14If+k4TrfK61cfcaWu6zyRSIDVsh5vNppfE0J8XVML/1ooYO1Uv7+01Bq1Ws0XI/LrOGfXFwrFUcdxwHXdbmIThRCg67rquc2/IaLxtWhjrFlRamZmhk9OTor5SvWuQrH4GsMwuvblpJRSVVWWzmTAdZwfS6CPH8rqd+5GDI7PuZibAxwfb//b3NwcLC8v0+Tk5NNYcmXFGgOFfhsA/yCd1sumYQgC6Jo1gYAikUwwz/Nfunko/y8nY+orp6aUmudlG06SKOXF/mx0kpRLeVhKJpvf37s3PA7EmmlCisigRiP+91QUi4dhWiR0eHMul/1Uo9FY64YgE4kE8wP/mCeDy8FWnXwewDTj3V8uR9RoIMoc0fbHChbuxmC+Uv1Eeaj0h7WaEXYrg5eIJCKyQiEPVsv+GRHdKnxrZmRkpHVabI6P0+RxuDBNKnuy9XZEfHcmk95mGqaUUmK3/CREJAqFPDcajTeNlgtf7rUVgatFNZbrzfFEIjEbibt0ixxEJpPhQeA3iejmcj7ztx2TfZZIWd63j/bs2XNK+S0iwmkAnO6IckQP5Gi1ep6maH+R0rS3tFotEEJQNyaCiEQul+OmaX5vy6bSVf0s6BF3VCq1t2WLhb83TTMeQfj+kZXFoxdeeumlfk/u0zB2cOIHJFGi7YqKT5JSSpFKpXjb4Sj+zG01PjY2NmZ3qkLHx8fpTKThOgSyGpuHDx8upXOlD3FFeXcoBPieJ7uReUxEMpVKoeM6j24uFy4DAL/9JHojX8eeOn4DhEFws6Io0C1fExGFhUKBB0HwYMv2XjJUyH4qsug4EeEEYjg5OXlaEU9EpL3tMm2xqm5e2VouHxnKp9/abDV+R1GVIJlMopQy9kJGRN5oNKSu66+oVBsvO1UJ7tTUFIN18ChH37lr1/79+1UiQtnFWppyuax2ivq6eK8KAIAM5B9nchlNCCG7RQ7ZbI4DwROu615Vzmenx8bG7NnZWYWIcGJiIozwRmeAFzoem9u2bauVC5n3uL7/OsZYTdd1JqUUXcAms21bFvL5X67UzTcgIs3O9i7ipnSsh/llY3cioV7dbDa7ksdORGGxWFAsq/WtamVhz86dOxud5Ku43tdo0sJVArmfObJQfyyT0b6aTGp5z3NjszUiykQiwRzHfg8A3Ltv374Tvm7v3r0S9u7tCJHSvn37TgrePXv20MMPP6wUi5coW7YAzc/PP+21W7ZsoYceeohddtllzvEWS7cFTmdnZwkRaaFSp+4JbEmKokxdud+OtMCKZY1JT7y5YTapG5atlFLk83nuut6DtWbttRdt3Xpk//796q5du0KMWWK9Cpsd5ex/WlioXpnUk99IpzPn2bYV27fHGIMgCIlC+R4i+lIvoxnKU6aEfJee1tGoGyKu91VKKQqFotJsNL/dMqu/tnPnTreTfNXl8JwEANi/f7963mjxe8cq1et0Xf9mIpHQfd+PddwgIt5stogx/pqFhfr20dHioc5Ro6OuvNhsjpAb7uOMZSsrRhIA4D9PvPKkp7nKiknlkbEkgpmsrADxZPppr1hcMWj7hRfzY0uNSQD40UCvAhgAyMAJ3lYq5jPd8D20LYcsd1z3IWO58aqLLty6NEukrPaHdQmbHaJQEPHA0aWlq3Vk39M0bcxxnLgbGLcsW2qp1IsrtdqvbC6X7+sVVhREFI/X6wUI8XVWy4a4DC2llNlsltt26yehZ73+ggsucDvJV71C0e7du4P9+/erYyPle48uLr8lk8n+kxBCxElLRUSUUoTFYkEzTeONAHBrB7CdhB0RBEmF8Zfr6TQEQXAaWUoCQASSBHQSDVYpJWipBLiOn4LBgChBSVlYrr/FdX2IG7mIzu888L2jtUb9NTsvPG+pFxvXcTjqkMSjx5bqr9VT2j2JREILgoDiHZVIplIa8z33bQBw39zcHPbMgtAFf0U2ny6bZiOW+UNElEgkwPN90/LsyfNHR6312gV3794dEJGKiHceq1Q/XC6XPlSr1eNGYjAIQpAEN0QEIY7/vpKoZVmWLqWkM+0zgh1B9We+XHpewKidpPMLPWYi3KwYxos0Tbsk6oMSR0OVOOcECKHj+r++87zzjq468kKPU6bD/fv3q2Obij85Wln5g2Kx9LnANGMFAhCB2bYLUsJ1hw9Tats2dOL2DTmpk5JQXs8Yoy7EVaWu68x1nfeePzLyWEe7ch1xFRIR37Kp9GHDMH+SyWR4lMK95udjOw4wZC86tFC/IDpfs2ckN7WByzrqRae72s+98+dTV2RpDQrFAGBPxJ5C4HXpdArinrOJSObyWW5b9v8YGyn9cP/+/Squo6RbtIEpW0eGPm8a9bvy+XxMbCLzPFdqKe08TavvjitCfdIF8Pjjj2tEdIXr+hhT5Vpks1lumOYPto4Mfb7Xptspzn0QeZPfH0VjMNYxQwiRzWWTKYVdAQAwBzBYwLAedRfTso0r+Qo/ELHSwdtJUClm1BsHt2wq/RkRsV27dm2E3qMkIlSSyvscx3EYYyxmerrUdQ0E4lW96pTHEunCcxmy7Z7nQszdC4UQoIIyBRtbASdmZoiPDhe/Z1nWbDabZTGtCGKIAEhXQMQQ09ODBQw9Dunu3btXLiw0N0kJl7mOAzErGCmZ1JCE/HNEdCNrjzYAm3Jubo5vyud/7vveF/P5HMa0jDAMJQDAS55svNRtguCIu1O6rsTMHxDpTIa1LOv+oeHsXK+dkqcbw8Nthw1j+MkuhMyZH4RARC8AABgfh4EKNqxPlTFP0sW6rmcjCTlcq/WQ1DRuGOZRkO5MFH7csDkcHx8nIkICdptl2TKeHwLR8zwAgEuOHTumdyJsXZ0IQnohaz97iuWcVBVgjH0B2++zoWb4+Pi4AACoL4ffMRtmJZlM8himHPqeBwSw4/F6vYCIp8x1GIwuZvgKeammJeLujFLXNQCg/zM6OmpFPTppIy1cAIDRofxPPNd7KJ1OI9HaWgsSEQa+D4i4OZHIbuvFMYMh4HOEkLHemDGmmGYj5BLv7pWp82x9EUTEL754uAmA39dSGqzVokFEDMMQGGNFzZVbAQCG9+wZEMT62BE7u/EunusDKnAXEWGUPr3RgyMiMc7vTiTVNa8XbJsMMp1Oc8nk+T0hCEnyPCHCNb8xEclkUgNJ8uDwcO6xXjTJjbELIUf8IWt3EI8ZP9cZqnwzAED2gQcGBNFjN0Tbowfb29HjNWOTVFVltmUZocUejCwH2S/fjyTcGwYiriNdKooCBNQrC4INhWEYx0tMiYQKQPSzThPSPgIZSaKHPS92kg1xzgFIbgYA2LVr12AJ93a0TVqSI0IIWCs0EVEmkklAhge3bs1Xe5EnEIcgOMCjrVYrZIyt+QhMRMA4gBQ0Cr3pjg35mPVNxDkCIHusV6GWOJMggB2zbVvEDCkR4wjI1QIAwMMPPzywIHoYwUBEmpqaYgCYEUKuWR+UiEDhHIjocK/yBOJgU1FEBYiMuAJAJAEQWb6vunufYDaW+tFMVYRjAKIdt9KWIYAUIjNYwrBeeRAqIOpr9N896YtiDAEIK/34Hefn5x1gWI+SfWmN3xGibS+3Gvd9RRBEAIgs6MdJSDojHgKEscOdCABA7RqJSy4ZrODeLx4OCGpHnmqtFkS0itw+s24BAOCRRx4RICnshs6RBKH2twXRp6PBTOy2VTIY62YDUreV0wbjWfsguiCliABSUqYPJdKBsTBNRMm4OjIkARhjbRmyhx8eIKfHY2FhISAgF5GtOQLVMb8RZK4fCf7FL36xiogpKWUsKwkRgBGzAQC6XdXJpJSxTZz2JNCWPiMIAABIJFiZcd6ZBFy7nCyBkNRqnzAuGVgSPR67du0KEdq+o7VGHogI2xsDjvYjQWjaUE5IKgsRxmrUhAiAgE0AgPGOaGYXjxh1xlicngYohASGcGE/JEk9w2vAYHuUrSbi6VwQcKTlwdJdlyS3Tq2EwTmLk8OCQRgCIVwQFQ/KPumYhgAAXMOtqqpkwzCMpQ1BAEBI1d4cMQAqihLLv4Ge54EAuHRhYSHdb5NAgLtUhcXdPdD3fQDkiwAADzzwwGAlr4faOtECj6kc6HseIOAFi4ZxXtu07At/RFuzUwTPz2QyELNuCaUgQKD5jtp2dy0IhMe5wtec/YiIzPc9mdK0UZZMv3C1wm8/lAsj4pVBjGy1SGiEua7rSybmI/NXDtZw7wlCAjzOOMYJAaIQQuRyuSQSvpSIcG66Lxzzbe1OxImnRVvWWkzo+4BcOdQpBoMuK0o9zBi7Pl44CWRK15hbc25AxB/Ozs5uKEu3TVQmF+r17YzY5ZZlrbmADBFJURSUUi44Rn1hEM3o/XhqF6SfCRFb04Oiwq83IuI/zMzMUB8kgolKpZKRRK90HGfNMo/R5oWu6zihK5/oBTYVCfBAGARxQ57MthwAxBsrFfrQpk1gbXBaKwMgiQLfnCtmtXoMsVMiomQyCZ7nPdrR1xwsYeh1Na5s12LggTjk3hEfbrVaxLny6lrNPr9YTB3eyD4nUVPoUGLyNflcdjSmzCMlEgl0XeeJsbHSfC/qoBhyeMB1XUtRFFyro7LTsq6QL2wJof4ORKSN6o4dHXHkAlEaCN5lW278Ooy2D+P+zjObHqzhdcmCxcD+9zAI55PJ5JpLop86ZmRTbuC8N8Im20jya2NUvi8M1x7e7JBBMpkAIHiwV3VQbHOhcAiIHtY0LS77oG3bpKj85nq9XhgfH5ftfHrYiFJaKZfr7y6U8ue5rhNXxp8FXgCM4T1PgnfAED2PZMzMzPCxsTEbGN7fBWzyRqMlk1ryv1QqlQvHJ8bFRliCkUarXFw2b8wVCrstqxVLuJbaKcwgAb/fM8k5RCRA+F4yqcRq3x5ZETKfy406vvg4Isrrr79+Xa2ImZkZjojh0pK5U0smb242WjKuEnIikWCWZa0kGP0Y+iuMe06PPZHmBhJ8ExmClBLjNb4NSdNSumSJT2O7TR1bb78YAIjDhlFSVHar73ky7oJmjCnNRjNUAWd7JjkHAAAqu9O2vbialMAY44Zhimwu/9tHl6o3dvpVrNfRYs+ePXTgwIEEKfiFRCKRjhtfRkSRSukEgHPFYtGIYukDByWsX8m3yhLfaJgNR1EUHnMD46ZpimKxcM2xSu0DUb8KdR2PvQwRKSHgM5lMdsxxnLgy/kLXdQiF+MnQUO7RyOcnexKP/Vkud79l2z/TUilGccrnIqZ0XVemU/rnFhZW/lNH7nudJkAOjW77TD6XvbzZbMZucdbusygRkf6xF2msg3Hq8zURsXJZPyKlvCedTscWe0FE1mg0RSaT/osjlZU3IGLQa5JY1YIvXFiuf6SQz99gmmYYs18LAACpqgKcsa9EmxbvVbEWn0AMFa7c3gX9v0iiLQAi0pMZ/a5Dx5Ze1G4c0puJmJmZ4Z3dfqna+GQhn32bUTdiT0BbKSvJGmbjGAj/bgDAjtblYMA6efwj8VqmfBa6UDQUyQeyIAhkOqV/8cj80q8iYtBpZNyLY8W+ffsYIoYLK8af5vP5W0yzEcKqlpcxwpvcNBuOiuqXe3n0ZU++ccjuMM1GI64p154IxlzXlQg4nMtlvl1ZMa7ZvRsDImKdBd2lbtfK5OSk2Ldvn7pca34+l8/+vmGYIXSnY7VMp1MICLePjIy0BseL9R8TEyCICK3Syl2mYTyuaVpsC5cxhr7voxAimc5k7qwsm7+xe/fugEU6pt12SE5OTorluvWRfC73581mU0gpu/EZIpvNopDizlJJPxz53mSvqjklEfGRkcyiFPLz2VymK7LgjDHmOI4kSSU1kfjGcr35vs4DIyK+VqIgIpydnVWiluvhseXl51z9quu+m81l3lGvG7HZucPQiqIw02xaIYrbOqHTwZJd94MGzc3N8QvwApcBfELXNYy7eXVIIggCCsOQpzL6HUtG82P//uijyShUyIiIr8Wi6GCz027v0KGl0appfzWb1W9pNBpCSsmxO5YQcxxbArBbAQD27NkDPe0/EK0JDDFxa7PRbCmKyro0Ecz3fen7PstkMrdWTes7K4Z1OSKKyclJAQAwOzurRBPCIqvgadfU1FRnwpROEc/ExET44IML6eV664+0hP5jNZm8ol6P3/l5NUPnchkmRPg/zxsaOtoh0sGChQ1pYUBEiBR8tl4zD6e64CfrkIQQAqxWS+YymfeXN2+9d3GleTUiSkQUiEinwyYR4czMDJ9tY5N3sDkzQ3yl3npntqjvT6VSr6/V6iLyQ8Q3a6UUuVyOua5715bhwv5e96BRVjmE+HlD6aMLy/W/LJWzU9WVelcWHCIyIiLDqItsNneV4zj3LdcbM0TKbcPF1A/OoD0f7d2798kfVlasMcnkGxni76Wz6Z2tZgtabYek0iXTUCaTScU0W1UIvY9GuRyDo8UGtzAYGRlpza/UPpRKabe7riu6EaaMdnOs1eoik8ns4ox9e7ne/DoR/t1wMf0dRPTOZDPp/OXoUbOspuG1CnNu0lL6LtdxwDBiN5B+GjwVRQHXdQMm8UNEhL3u0aIc1zeQLS7Cx+v1xlt1Xf8lx3FkN5rJticCeSeykMvl3+S6zpuWqo0DC8v17zKEH8hA/puf4vPe0pJ90UUXBQDAlpaWNM4zBSHEdq7iCwDgKgnyymwuU3QdF4x6XQAgixutOB6QqqpI1/Nv2TI6urRe3ckH4wzaKZbhjsUV47dyuezLG434UarV4XnLsiQAYC6Xu04Icd1yvXlwYaX+XY7K970weAQDfjQIatb27dv9KH8hubxs5QUT2xTEy4CxcQQa19Pp0SAMoWGaAoBYF8kBiEjk81lleaX26a2byz8lIt6xxHtOEJ06/NFRtCpV4ybO+TcZY13NOIsmlEzTkADAdF2/NJlMXBqG4t3NZlMmAjISpU1GZcV0AYkTT+QIgnxST+qplAZCEtiW1SEGRGS8y15nUlWV27azFDqNOwaFWdBHiVPtCsj5lca7PM97QFEUNW6ey/GWLgBAo9EQAICapl2YTWUvlJJ+VzYaQIwMniyYi8uGjW2PZhYY5hOqmtF1HQgAHNsG0zRFtCfybiY2EpHUUppiGI0nNE4fjNZlz4+9yvFMHe2Yd89Xqn8zNFz6w5WVesgY62YeA3aY37Ztadu2BABkjHHOeYlzXkLGAIhASAkiFOC6LkVmZZTvwHiPdioMgkDqur4JAL40MzPzBgCQU1NTbO/evQMfxMbnRXBEfGR+ceXmoU3lv6pWu+OUPsEmBq7rSs91JUV4VVWlwDkvtHmEQEoJQgjwfZ+CIBCrcnF6gU3inEuGjJGUvzU0PNToCOCsYhCE6WnsKUGsOmpwAHj/Uq3xK/l8/nLTNLt5jjqetVnkfCEpJQRBQMfrAkS7hLJOQGSWZclyufhr41e9ambfvn2TkbbEgCT64KgxOzurbNk89NcLy8YVpVLhhmq16xvY07AZrTgKguBp2GzrXRJ2sNklQ+Zk5kNYKGTV5eXaR8ZGyt+NonjhcTdMvbB2lZM4hQgR/YWF+o2u6/5LKpUacRxHsrjNJU7vMOoLBWLGGKtW62F5qHjDgCSg76IaU0SsWa2+U2lav5zNZi9pNps92cBOAE88XhS310NKGZZKRbVWM78xNlL+YLR5i1U1K3zfvn3iovd94O08pb9dOragLmZVKqcx5w4drVRvSOv6d1Q1oQWB31OS6KfBGFOqK88kienpaewI4g7GhkU1EIeGGocrldcxZD/U9dSI47iiR+b9hg2SMszl8kqzZf3UYvLNUURNrk7YW3ruczss9RyuJScoDKCbXMlOZc4RkbJ1pPwjy2q9SVW5jDQjfmF20A5J5Iu5DkkwAMDp6UGfhX7wR2wbGTnoWdb1RNRIJpOcpBTnUAvCMJ3NKp7nHDJaxmt2lErm9PT0SRW+EdCRnisoDD3pe6JbFzvNRIREpGzdPHynbVmTiqKQoihMxm0ycZaRRK1qBIVS7obxq199R+QYGhwz+sAfQUR8y5bh+23buRYRG1oqxeU5QBIkZZjJZJXQ9484nv2qi7ZuPfIMp+QzFXYYAPLoCNK1i53BRIREpGwZGfqqY1tv4Ar3NC3F5DnE1mfwDNTqihFmMtk3L67Uv7y4CPpgifYNSShjI+V7LdN+NSAsZTIZTlKGZ7HlEOQLBcUPvEdbbusVWzdtenQjc3HYGU5ESETK2Obhr7mO+ypAWM7lclyexROxtj6PBIjsQj9lJo5zrA7GxpFE28rdWr7PbNQnAt//eaFYVM42bFJ7hKVSQbVd576l+srEtpGRgxudqMee7URs2VT6vm02r3A978FyuagAQCilPKeTiaSUYbFYVCzbvhfC3JXnFwr1zqQOlmjfkATfvmXLI3WneYVt298eGioqRCDPBp8ZEQnGGJZKBaXZsL74qFG96uLzz5/vhyxe9mwnYnZ2Vtm6ddOji0cef3mjad+ey+WURDKJ5+qR40lysKx7G9XKdSMj2OpU7A1Gv6Vjz/ALR0eXvvvb7/jVRqP1MV1PMU1LMSIK+5HMO1ZDJpPhqqr6ZqPxX4eKmbe+dNs2p9dFWD3r7j0xMRESEbv00ktbw4X0O5uN5tsZYqVUKnIiknFb3HX54Qto3xPFJQezWrlux44dJhGxubnxgZOyD8fk5KSYmppie2Zm5FAh+yee615HIA8WSwUFEbFfohwdYlAUBUulguIHwf9zPf+KTcX8X8/MzPBeycetC0GsCjMhEfGRofwdlm/vdmz375OaxrLZ3GqioI18+LlcjidTKRY1vqFukMOg7Lu/x969eyUyRkTEN5Xz3zBXKi9uNa2/UlXVzxeKnIiIpBQbYVF0sMkYw2KxoDDO642m9aePP/rIFVuGC/fPzrYFkPpJmEiJ2bGoU7txFADesbBcv52kvFnX9VcqqgrNRgOIKIxy1FkvH3wn9JhIJHg6rSuO4zaajcaniehHiqp+MZVK5c40G3RADnC2e5RX1xUZAPC+Sr31Bcex/puqqm9Ip9O82WyCEKKDTexVBm8Hm0QEiUSCZzJpxbJs23Kc233L+/joaPHQU93gsO8cq0qXQk2dQpU5AJirGK1rFCFuYoxdm8tlFdf1IGoxFj5VcIWx+mVG/Q0lESHnnOt6mjPOwLasedtyv+BJ97bR4fbDr1Qb1wLA1zVNy7uue0qSeNbkgBBGJEhxdQ0xKrlfZ8uLiCjENtnTWsVlu6FC1qMwaAdvDwLAGxer5kss276JMfa6XC6b9v0AbNvubGSIABgVaHUFm4xzntZ1zjkHy7KXrJbzJYH8bzdltUcB2oJJ4+Pjol83H6Vb6a8AIGZmZviePXskIn4LAL61UK1ealnujUIEr1dV9ZJMJq0IIcH1PAh8H1YfQzrFLyd+/06PEAQiYpxzlkwmMZFIMCKAVqtpub77AxHSP3osvGtbPlPrtF2LwHHvsUr1Oj2lf0PTtNzJSOLZkgNDZElVy2YyGgjRRhfEcogSpFQEx/bU9WMHqekJpkAup3DO1rJZQ1IBWKqZJcYY9mNqdmTpsujn+wDgvnrducCynUkhxBsZYy/K5bKKlASu60IQBBA53c8Am20VvNXYTCQSmEwmGQFAq9FwPc+7V5KYCR382uhodqmDzenpaZqYmOjrcKzSbSfRqoVJiHgAAA4Q0ZRp2i+ybOcqKcIrJdHzEXEsm81yrjAAApASgEi2ZyTqGITR5CAiMNZ+je/74Lqu7fveY57nPYDAvqdoyj0lXX9idT/G6WmgyAssIgHRe49VqteejCSeDTlMTwPt3QugClHzpPcHfs1XQUqC+GUq5CVVHqL/b71u0tPpf4kEPzBa3h95nh0CcFxLE1RLZYwRawxv3uxBH6dnr2pgg4j4OAB8FAA+Wm02L2217Akp5QQAvRAAzstms1xR2pIOUgKQXIXNTqEWIrBV2AyCABzHcYMg+I8wCB4AwFkK6Z5yOf3YamxGa+OsiPopvTLtOpMxNzfXOVvtj66PViqVDKn6Lzmeu0O0xEUAcowkjRBAERFVIlLbvyOJgDWQoCqBFhXGDwkpDibSyYOlVOroamdO57Mic02cKIfjRCTBOWdCiGdlOXQ+d3h4uAkAn+rx7tfTBTM6Wn4YAB4+W+67m0QxNwdsYgLDcjZ7AAAOAMAniUirNpsXNG3rQiR5EQJulYQjSLIEiMmoj4ZEJAHAWkRUQ4QFSXiYIfw8yZMHCwXtyGoMEhHOzc3xE2HzF5IgjpuMqFlp2/cQVaO1AOCn0RXn8Mzn5uZwfHxcnq5G4gQk8c+pVCrrOE5QKhfVZtP6UWMNDskeNQVaN0/21NQUm56eZl3oWg39bi6fCJurrAoW7ewuAPwsumJiE3B8HDrYPCuzjtl6nQMjteBwVYj0SbXq2VlarR7MpqI/V73maa+L/h8RUUxMTIRnupifTBkfKd9rOfarAWC5XCqqrZY116hWrl1LtCL6Tt2+aF3Dgl2457OJHE5EFtH3EMdjM7p4lJ+wGpdsZjU26WkYjrCJ4dke+VI20HF0ykWw93TAjpm7j4g/OlZZeStn9Ce1ivv6nTt3NGZmBgK1MMjIpIEO6VPj/wMGSNRPcBUBmAAAAABJRU5ErkJggg=="   # logo QITO en version claire (lettres claires, carrés bleu-vert)

CLIP = ""   # modules à angles droits (ancien coin coupé retiré)

# --------------------------------------------------------------------------- configuration

# config.json du dossier de données (installation) ou, en développement, .streamlit/secrets.toml
try:
    _secrets = st.secrets if len(st.secrets) else None
except Exception:
    _secrets = None
CONFIG = SC.lire_config(_secrets) if not DEMO else {
    "sqlserver": {"serveur": "DEMO", "base": "MERCATOR_DEMO"}, "mercator": {}, "client": "Démo", "licence": "", "source": "demo"}
if CONFIG is None and SC.INSTALLE is False and _secrets is None:
    st.error("Configuration introuvable. Copiez `.streamlit/secrets.toml.example` vers "
             "`.streamlit/secrets.toml` et complétez les informations de connexion.")
    st.stop()
CFG = dict((CONFIG or {}).get("mercator", {}))
SQL_CFG = dict((CONFIG or {}).get("sqlserver", {}))


def ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", name or ""):
        raise ValueError(f"Nom d'objet SQL invalide : {name!r}")
    return f"[{name}]"


SCHEMA = CFG.get("schema", "dbo")
U = f"{ident(SCHEMA)}.{ident(CFG.get('table_users', 'USERS'))}"

# --------------------------------------------------------------------------- disposition des modules (par utilisateur)

ICI = Path(__file__).parent
MODULES_VUE = ["k1", "k2", "k3", "m04", "m05", "m06", "m07", "m08", "m09", "m10", "m11", "m12", "m13", "m14", "m15", "m16", "m17", "m19", "m21", "m24", "m25", "m26", "m29", "m30"]          # ordre par défaut de la vue d'ensemble
SPAN = {"m30": 8, "m24": 8, "m25": 4, "m26": 8, "m29": 12, "k1": 4, "k2": 4, "k3": 4, "m04": 8, "m05": 4, "m06": 12, "m07": 4, "m08": 4, "m09": 4, "m10": 8, "m11": 4, "m12": 4, "m13": 4, "m14": 12, "m15": 12, "m16": 12, "m17": 12, "m18": 4, "m19": 6, "m20": 4, "m21": 6, "m22": 8, "m23": 4}  # largeur de chaque module sur 12 colonnes
DISPO_FICHIER = SC.DONNEES / "dispositions.json"
_disposition = components.declare_component("sonde_disposition_v78", path=str(ICI / "composants" / "disposition"))


ALERTES_FICHIER = SC.DONNEES / "alertes.json"    # ancien stockage (importé dans la base locale au premier démarrage)

# ---------------------------------------------------------------- base locale de Sonde (SQLite)
# Tout ce que Sonde enregistre lui-même (dispositions, réglages et états des alertes, historique des alertes) est dans
# un fichier SQLite à côté de l'application. La base Mercator reste en lecture seule : on n'y écrit jamais.
BASE_SONDE = SC.DONNEES / "sonde.db"
_verrou_base = threading.Lock()


def _base() -> sqlite3.Connection:
    cx = sqlite3.connect(BASE_SONDE, timeout=10, isolation_level=None)
    cx.execute("PRAGMA journal_mode=WAL")
    return cx


def _init_base():
    with _verrou_base, _base() as cx:
        cx.executescript("""
            CREATE TABLE IF NOT EXISTS dispositions (cle TEXT PRIMARY KEY, donnees TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS etats_alertes (utilisateur TEXT NOT NULL, alerte_id TEXT NOT NULL, etat TEXT NOT NULL,
                modifie_le TEXT NOT NULL, PRIMARY KEY (utilisateur, alerte_id));
            CREATE TABLE IF NOT EXISTS journal_etats (id INTEGER PRIMARY KEY AUTOINCREMENT, moment TEXT NOT NULL, utilisateur TEXT NOT NULL,
                alerte_id TEXT NOT NULL, etat TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS historique_alertes (id INTEGER PRIMARY KEY AUTOINCREMENT, alerte_id TEXT NOT NULL, type TEXT NOT NULL,
                niveau TEXT NOT NULL, titre TEXT NOT NULL, detail TEXT, debut TEXT NOT NULL, derniere_vue TEXT NOT NULL, fin TEXT);
            CREATE INDEX IF NOT EXISTS ix_histo_ouvertes ON historique_alertes (alerte_id, fin);
        """)
        # import des anciens fichiers JSON, une seule fois
        if DISPO_FICHIER.exists() and not cx.execute("SELECT 1 FROM dispositions LIMIT 1").fetchone():
            try:
                d = json.loads(DISPO_FICHIER.read_text(encoding="utf-8"))
                cx.executemany("INSERT OR REPLACE INTO dispositions VALUES (?, ?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in d.items()])
                os.replace(DISPO_FICHIER, DISPO_FICHIER.with_name("dispositions.importe.json"))
            except Exception:
                pass
        if ALERTES_FICHIER.exists() and not cx.execute("SELECT 1 FROM etats_alertes LIMIT 1").fetchone() \
                and not cx.execute("SELECT 1 FROM reglages LIMIT 1").fetchone():
            try:
                d = json.loads(ALERTES_FICHIER.read_text(encoding="utf-8"))
                maintenant = datetime.now().isoformat(timespec="seconds")
                if isinstance(d.get("__reglages__"), dict):
                    cx.execute("INSERT OR REPLACE INTO reglages VALUES ('alertes', ?)", (json.dumps(d["__reglages__"], ensure_ascii=False),))
                for u, etats in d.items():
                    if u != "__reglages__" and isinstance(etats, dict):
                        cx.executemany("INSERT OR REPLACE INTO etats_alertes VALUES (?, ?, ?, ?)",
                                       [(u, a, et, maintenant) for a, et in etats.items()])
                os.replace(ALERTES_FICHIER, ALERTES_FICHIER.with_name("alertes.importe.json"))
            except Exception:
                pass


_init_base()


def lire_etats_alertes(user: str) -> dict:
    try:
        with _base() as cx:
            return dict(cx.execute("SELECT alerte_id, etat FROM etats_alertes WHERE utilisateur = ?", (user,)).fetchall())
    except Exception:
        return {}


REGLAGES_ALERTES = {"licences": 10, "seuil_licences": 90, "heure_debut": 7, "heure_fin": 19, "docs_max": 5,
                    "sauv_h": 24, "checkdb_j": 7, "express_pct": 80, "disque_pct": 90, "bloc_s": 30,
                    "fr_jours": 7, "fr_baisse": 1, "fr_annul_min": 3}


# types d'alertes : clé → (nom, gravité, catégorie) ; chacun peut être activé ou désactivé dans l'onglet ALERTES
TYPES_ALERTES = {
    "postes": ("Même utilisateur sur plusieurs postes", "crit", "UTILISATEURS"),
    "double": ("Utilisateur connecté plusieurs fois (même poste)", "warn", "UTILISATEURS"),
    "horaire": ("Connexion hors des heures habituelles", "info", "UTILISATEURS"),
    "fantome": ("Session fantôme", "warn", "SESSIONS"),
    "licences": ("Licences presque toutes utilisées", "warn", "SESSIONS"),
    "version": ("Version différente", "info", "SESSIONS"),
    "veille": ("Document bloqué par une session en veille", "crit", "DOCUMENTS"),
    "orphelin": ("Document bloqué sans session", "crit", "DOCUMENTS"),
    "nbdocs": ("Beaucoup de documents bloqués par la même personne", "warn", "DOCUMENTS"),
    "sauvegarde": ("Pas de sauvegarde complète récente", "crit", "BASE"),
    "maintenance": ("Aucune tâche de maintenance planifiée", "warn", "BASE"),
    "express": ("Base proche de la limite SQL Express (10 Go)", "crit", "BASE"),
    "disque": ("Disque presque plein", "crit", "BASE"),
    "table_croit": ("Table qui grossit anormalement (+50 % en 7 jours)", "warn", "BASE"),
    "pages": ("Pages corrompues signalées", "crit", "BASE"),
    # onglet FRAUDES (visibles seulement des comptes qui ont droit à cet onglet)
    "fr_suppr": ("Ticket supprimé après encaissement", "crit", "FRAUDES"),
    "fr_vide": ("Ticket dont plus rien n’est encaissé", "crit", "FRAUDES"),
    "fr_baisse": ("Montant encaissé baissé après coup", "warn", "FRAUDES"),
    "fr_annul": ("Utilisateur qui annule beaucoup de paiements", "warn", "FRAUDES"),
    "fr_achat": ("Vente sous le prix d’achat", "warn", "FRAUDES"),
    "fr_force": ("Prix forcé à la main", "info", "FRAUDES"),
}


def lire_theme(user: str) -> str | None:
    """Thème de l'application enregistré pour un compte (choisi à la connexion)."""
    try:
        with _base() as cx:
            ligne = cx.execute("SELECT valeur FROM reglages WHERE cle = ?", (f"theme:{user}",)).fetchone()
        return ligne[0] if ligne and ligne[0] in THEMES_UI else None
    except Exception:
        return None


def ecrire_theme(user: str, theme: str):
    if theme in THEMES_UI:
        with _verrou_base, _base() as cx:
            cx.execute("INSERT OR REPLACE INTO reglages VALUES (?, ?)", (f"theme:{user}", theme))


def lire_reglages_alertes() -> dict:
    try:
        with _base() as cx:
            ligne = cx.execute("SELECT valeur FROM reglages WHERE cle = 'alertes'").fetchone()
        r = json.loads(ligne[0]) if ligne else {}
    except Exception:
        r = {}
    reg = {k: int(r.get(k, v)) for k, v in REGLAGES_ALERTES.items()}
    act = r.get("actives", {}) if isinstance(r.get("actives"), dict) else {}
    reg["actives"] = {k: bool(act.get(k, True)) for k in TYPES_ALERTES}
    return reg


def ecrire_reglages_alertes(reg: dict):
    val = {**{k: int(v) for k, v in reg.items() if k != "actives"}, "actives": dict(reg.get("actives", {}))}
    with _verrou_base, _base() as cx:
        cx.execute("INSERT OR REPLACE INTO reglages VALUES ('alertes', ?)", (json.dumps(val, ensure_ascii=False),))


def ecrire_etat_alerte(user: str, ident_alerte: str, etat: str | None, actives: list | None = None):
    """Enregistre « vue » / « resolue » (None = remise en nouvelle), et le note dans le journal des états.
    Les états des alertes qui ne se produisent plus sont retirés (leur trace reste dans le journal et l'historique)."""
    maintenant = datetime.now().isoformat(timespec="seconds")
    with _verrou_base, _base() as cx:
        if etat:
            cx.execute("INSERT OR REPLACE INTO etats_alertes VALUES (?, ?, ?, ?)", (user, ident_alerte, etat, maintenant))
        else:
            cx.execute("DELETE FROM etats_alertes WHERE utilisateur = ? AND alerte_id = ?", (user, ident_alerte))
        cx.execute("INSERT INTO journal_etats (moment, utilisateur, alerte_id, etat) VALUES (?, ?, ?, ?)",
                   (maintenant, user, ident_alerte, etat or "nouvelle"))
        if actives is not None:
            ids = list(actives)
            marque = ",".join("?" * len(ids)) or "''"
            cx.execute(f"DELETE FROM etats_alertes WHERE utilisateur = ? AND alerte_id NOT IN ({marque})", (user, *ids))


def historiser_alertes(alertes: list[dict]):
    """Historique : ouvre une ligne quand une alerte apparaît, met à jour « dernière vue » tant qu'elle dure,
    et la ferme (fin) quand elle ne se produit plus. Les alertes d'exemple ne sont pas enregistrées."""
    maintenant = datetime.now().isoformat(timespec="seconds")
    reelles = {a["id"]: a for a in alertes if not a["id"].startswith("demo:")}
    try:
        with _verrou_base, _base() as cx:
            ouvertes = dict(cx.execute("SELECT alerte_id, id FROM historique_alertes WHERE fin IS NULL").fetchall())
            for ident_al, a in reelles.items():
                if ident_al in ouvertes:
                    cx.execute("UPDATE historique_alertes SET derniere_vue = ?, niveau = ?, titre = ?, detail = ? WHERE id = ?",
                               (maintenant, a["niv"], a["titre"], a["detail"], ouvertes[ident_al]))
                else:
                    cx.execute("INSERT INTO historique_alertes (alerte_id, type, niveau, titre, detail, debut, derniere_vue) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?)",
                               (ident_al, ident_al.split(":")[0], a["niv"], a["titre"], a["detail"], maintenant, maintenant))
            fermees = [i for k, i in ouvertes.items() if k not in reelles]
            cx.executemany("UPDATE historique_alertes SET fin = derniere_vue WHERE id = ?", [(i,) for i in fermees])
    except Exception:
        pass


def lire_historique_alertes(limite: int = 500) -> pd.DataFrame:
    try:
        with _base() as cx:
            return pd.read_sql_query(
                "SELECT h.alerte_id AS id, h.debut AS Début, COALESCE(h.fin, '') AS Fin, h.niveau AS Gravité, h.titre AS Alerte, h.detail AS Détail, "
                "(SELECT GROUP_CONCAT(j.utilisateur || ' : ' || j.etat || ' (' || substr(j.moment, 12, 5) || ')', ' · ') "
                " FROM journal_etats j WHERE j.alerte_id = h.alerte_id AND j.moment >= h.debut) AS Suivi "
                "FROM historique_alertes h ORDER BY h.debut DESC LIMIT ?", cx, params=(limite,))
    except Exception:
        return pd.DataFrame()


def _lire_dispos() -> dict:
    try:
        with _base() as cx:
            return {k: json.loads(v) for k, v in cx.execute("SELECT cle, donnees FROM dispositions").fetchall()}
    except Exception:
        return {}


def _ecrire_dispos(d: dict):
    with _verrou_base, _base() as cx:
        cx.executemany("INSERT OR REPLACE INTO dispositions VALUES (?, ?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in d.items()])


# couleurs des modules : chaque thème change le fond du module ; la couleur du texte est déduite de la clarté du fond
THEMES = {                       # nom: (fond, accent) — 10 fonds sombres puis 10 fonds clairs
    "ARDOISE": ("#1F2730", "#E08A4A"),
    "NUIT": ("#1C2B4A", "#7DB3FF"),
    "ENCRE": ("#0F1620", "#4FD1C5"),
    "PÉTROLE": ("#0E5A5E", "#7FE3D8"),
    "ACIER": ("#3E5468", "#F2C14E"),
    "FORÊT": ("#2F5D3A", "#C4E68A"),
    "OLIVE": ("#4E5228", "#E8D27A"),
    "BORDEAUX": ("#6E1F2E", "#FFB199"),
    "PRUNE": ("#4B2A5E", "#E0B3FF"),
    "CUIVRE": ("#A4561E", "#FFE0B8"),
    "BLANC": ("#F7F8FA", "#A4561E"),
    "BÉTON": ("#C9CED4", "#7A3B12"),
    "SABLE": ("#E9DFC9", "#A4561E"),
    "GLACIER": ("#D6E6F2", "#1F5C8C"),
    "CIEL": ("#BFE0F5", "#0E4A7A"),
    "MENTHE": ("#CDEBDD", "#1E6B4A"),
    "CITRON": ("#EEF0B8", "#4E5228"),
    "AMBRE": ("#F2C14E", "#6B3A00"),
    "PÊCHE": ("#F6D5C3", "#8A2E14"),
    "LAVANDE": ("#E3DDF3", "#4B2A8C"),
}
ANCIENS_THEMES = {"CLAIR": "BLANC", "SAUGE": "FORÊT", "GRAPHITE": "ARDOISE"}


def _luminance(hexa: str) -> float:
    """Luminance relative (WCAG) d'une couleur #RRGGBB."""
    c = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def est_clair(hexa: str) -> bool:
    # texte foncé si le contraste avec le foncé est meilleur qu'avec le clair
    l = _luminance(hexa)
    return (l + .05) / (_luminance("#1F2730") + .05) > (_luminance("#F4F6F8") + .05) / (l + .05)


def theme_vars(nom: str) -> str:
    """Variables CSS d'un module : fond et accent du thème, texte adapté automatiquement (clair sur fond sombre, foncé sur fond clair)."""
    bg, ac = THEMES.get(nom, THEMES["ARDOISE"])
    if nom not in THEMES or nom == "ARDOISE":           # couleurs d'origine de SONDE (blanc en thème Workspace)
        bg, ac = SF, AC
        tx, mu, ln, wa, a2 = TX, MU, LN, WA, A2
    elif est_clair(bg):
        tx, mu, ln, wa, a2 = "#1F2730", "rgba(31,39,48,.68)", "rgba(31,39,48,.2)", "#B3261E", "#1F2730"
    else:
        tx, mu, ln, wa, a2 = "#F4F6F8", "rgba(244,246,248,.7)", "rgba(255,255,255,.18)", "#FF9A9A", "#F4F6F8"
    return f"--m-bg:{bg};--m-ac:{ac};--m-tx:{tx};--m-mu:{mu};--m-ln:{ln};--m-wa:{wa};--m-a2:{a2};"


LARG_MIN, HAUT_MIN, HAUT_MAX = 1, 2, 16    # largeur de 1 à 12 colonnes ; hauteur de 1 à 16 « cases » de 56 px (40 + 16 d'écart), 0 = automatique


def lire_dispo(user: str) -> tuple[list, list, dict, dict, dict]:
    """(ordre, masqués, couleur, largeur en colonnes, hauteur en cases) de chaque module, enregistrés pour l'utilisateur."""
    brut = _lire_dispos().get(user, {})
    if isinstance(brut, list):                     # ancien format : la liste seule de l'ordre
        brut = {"ordre": brut}
    ordre = [m for m in brut.get("ordre", []) if m in MODULES_VUE]
    masques = [m for m in brut.get("masques", []) if m in MODULES_VUE]
    if not brut:                                   # tableau de bord jamais configuré : vide, l'utilisateur y épingle ses modules
        masques = list(MODULES_VUE)
    # nouveaux modules masqués par défaut sur le tableau de bord, jusqu'à ce que l'utilisateur les affiche
    connus = set(brut.get("connus", []))
    masques += [m for m in MODULES_VUE if m in MASQUES_TDB_DEFAUT and m not in connus and m not in masques]
    couleurs = {m: ANCIENS_THEMES.get(t, t) for m, t in brut.get("couleurs", {}).items()}
    couleurs = {m: t for m, t in couleurs.items() if m in MODULES_VUE and t in THEMES}
    largeurs = {m: int(v) for m, v in brut.get("largeurs", {}).items() if m in MODULES_VUE and str(v).isdigit() and LARG_MIN <= int(v) <= 12}
    hauteurs = {m: max(HAUT_MIN, int(v)) for m, v in brut.get("hauteurs", {}).items() if m in MODULES_VUE and str(v).isdigit() and 1 <= int(v) <= HAUT_MAX}
    return ordre + [m for m in MODULES_VUE if m not in ordre], masques, couleurs, largeurs, hauteurs


def lire_pos(user: str) -> dict:
    """Place libre de chaque module dans la grille : {module: [colonne 1-12, rangée ≥ 1]} (vide = placement automatique)."""
    brut = _lire_dispos().get(user, {})
    pos = brut.get("positions", {}) if isinstance(brut, dict) else {}
    ok = {}
    for m, v in (pos or {}).items():
        try:
            c, r = int(v[0]), int(v[1])
        except (TypeError, ValueError, IndexError):
            continue
        if m in MODULES_VUE and 1 <= c <= 12 and 1 <= r <= 400:
            ok[m] = [c, r]
    return ok


def ecrire_pos(user: str, pos: dict):
    d = _lire_dispos()
    brut = d.get(user, {})
    if isinstance(brut, list):
        brut = {"ordre": brut}
    brut["positions"] = {m: [int(v[0]), int(v[1])] for m, v in pos.items() if m in MODULES_VUE}
    d[user] = brut
    _ecrire_dispos(d)


CATEGORIES = [("sessions", "SESSIONS"), ("documents", "DOCUMENTS"), ("utilisateurs", "UTILISATEURS"),
              ("alertes", "ALERTES"), ("base", "BASE DE DONNÉES"), ("auditing", "AUDITING")]
# onglets où chaque module apparaît aussi, tant que l'utilisateur ne les a pas choisis lui-même (mode disposition)
CATS_DEFAUT = {"k1": ["utilisateurs"], "k2": ["sessions"], "k3": ["documents"], "m04": ["sessions"], "m05": ["documents"],
               "m06": ["sessions"], "m07": ["documents"], "m08": ["sessions", "utilisateurs"], "m09": ["sessions"],
               "m10": ["sessions"], "m11": ["documents"], "m12": ["sessions", "documents"], "m13": ["sessions", "documents", "alertes"], "m14": ["alertes"], "m15": ["utilisateurs"], "m16": ["utilisateurs"], "m17": ["alertes"],
               "m19": ["base"], "m21": ["base"], "m24": ["documents"], "m25": ["documents"], "m26": ["documents"], "m29": ["auditing"], "m30": ["alertes"]}
# disposition par défaut à l'installation (onglets de catégorie : catégories, largeurs, hauteurs, positions ; page centrée),
# reprise de la disposition de référence du 26/11/2026. Le TABLEAU DE BORD reste vide par défaut (l'utilisateur y épingle ses modules).
DISPO_DEFAUT = json.loads(r'''{"categories": {"k1": ["utilisateurs"], "k2": ["sessions"], "k3": ["documents"], "m04": ["sessions"], "m05": ["documents"], "m06": ["sessions"], "m07": ["documents"], "m08": ["sessions", "utilisateurs"], "m09": ["sessions"], "m10": ["sessions"], "m11": ["documents"], "m12": ["sessions", "documents"], "m13": ["alertes"], "m14": ["alertes"], "m15": ["utilisateurs"], "m16": ["utilisateurs"], "m17": ["alertes"], "m19": ["base"], "m21": ["base"], "m24": ["documents"], "m25": ["documents"], "m26": ["documents"], "m29": ["auditing"], "m30": ["alertes"]}, "vues": {"utilisateurs": {"largeurs": {"k1": 4, "m08": 4, "m15": 8, "m16": 8}, "hauteurs": {"k1": 3, "m08": 8, "m15": 4, "m16": 16}, "positions": {"k1": [1, 1], "m08": [1, 4], "m15": [5, 1], "m16": [5, 5]}}, "sessions": {"largeurs": {"k2": 4, "m04": 4, "m06": 8, "m08": 4, "m09": 4, "m10": 8, "m12": 4}, "hauteurs": {"k2": 4, "m04": 8, "m06": 5, "m09": 4, "m12": 11}, "positions": {"k2": [1, 1], "m04": [5, 6], "m06": [5, 1], "m08": [9, 6], "m09": [1, 5], "m10": [5, 14], "m12": [1, 9]}}, "documents": {"largeurs": {"k3": 4, "m05": 4, "m07": 4, "m11": 4, "m12": 4, "m24": 8, "m25": 4, "m26": 8}, "hauteurs": {"m05": 13, "m07": 5, "m11": 9, "m12": 8, "m24": 14, "m25": 6}, "positions": {"k3": [1, 1], "m05": [5, 1], "m07": [9, 1], "m11": [1, 5], "m12": [9, 6], "m24": [1, 14], "m25": [9, 14], "m26": [1, 28]}}, "alertes": {"largeurs": {"m13": 4, "m14": 12, "m17": 12, "m30": 8}, "hauteurs": {"m14": 12}, "positions": {"m13": [1, 1], "m14": [1, 7], "m17": [1, 19], "m30": [5, 1]}}, "base": {"largeurs": {"m19": 6, "m21": 6}, "hauteurs": {}, "positions": {"m19": [1, 1], "m21": [7, 1]}}, "auditing": {"largeurs": {"m29": 12}, "hauteurs": {"m29": 14}, "positions": {"m29": [1, 1]}}}, "page": "centre"}''')
# modules masqués sur le TABLEAU DE BORD tant que l'utilisateur ne les y a pas affichés lui-même (eye du mode disposition)
MASQUES_TDB_DEFAUT = {"m24", "m25", "m26", "m29", "m30"}


def lire_cats(user: str) -> dict:
    brut = _lire_dispos().get(user, {})
    cats = brut.get("categories") if isinstance(brut, dict) else None
    if not isinstance(cats, dict):
        cats = DISPO_DEFAUT.get("categories", {})
    codes = {c for c, _ in CATEGORIES}
    # anciens onglets fusionnés : NIVEAU dans UTILISATEURS, FRAUDES dans DOCUMENTS
    FUSION = {"niveau": "utilisateurs", "fraudes": "documents"}
    ok = {m: list(dict.fromkeys(FUSION.get(c, c) for c in v if c in codes or c in FUSION))
          for m, v in cats.items() if m in MODULES_VUE and isinstance(v, list)}
    for m in MODULES_VUE:                     # module ajouté depuis le dernier choix : catégories par défaut
        if m not in ok:
            ok[m] = list(DISPO_DEFAUT.get("categories", {}).get(m, CATS_DEFAUT.get(m, [])))
    return ok


def ecrire_cats(user: str, cats: dict):
    d = _lire_dispos()
    brut = d.get(user, {})
    if isinstance(brut, list):
        brut = {"ordre": brut}
    brut["categories"] = {m: list(v) for m, v in cats.items() if m in MODULES_VUE}
    d[user] = brut
    _ecrire_dispos(d)


def lire_vue(user: str, vue: str) -> tuple[dict, dict, dict]:
    """Disposition d'un onglet de catégorie : (largeurs, hauteurs, positions) ; vide = celle du tableau de bord, en placement auto."""
    brut = _lire_dispos().get(user, {})
    v = (brut.get("vues", {}) if isinstance(brut, dict) else {}).get(vue)
    if not isinstance(v, dict):
        v = DISPO_DEFAUT.get("vues", {}).get(vue)      # onglet jamais réorganisé : disposition par défaut
    if not isinstance(v, dict):
        _, _, _, largeurs, hauteurs = lire_dispo(user)
        return largeurs, hauteurs, {}
    larg = {m: int(x) for m, x in v.get("largeurs", {}).items() if m in MODULES_VUE and LARG_MIN <= int(x) <= 12}
    haut = {m: max(HAUT_MIN, int(x)) for m, x in v.get("hauteurs", {}).items() if m in MODULES_VUE and 1 <= int(x) <= HAUT_MAX}
    pos = {m: [int(x[0]), int(x[1])] for m, x in v.get("positions", {}).items() if m in MODULES_VUE and 1 <= int(x[0]) <= 12 and int(x[1]) >= 1}
    return larg, haut, pos


def ecrire_vue(user: str, vue: str, largeurs: dict | None, hauteurs: dict | None = None, positions: dict | None = None):
    """Enregistre la disposition d'un onglet ; largeurs=None la supprime (retour à celle du tableau de bord)."""
    d = _lire_dispos()
    brut = d.get(user, {})
    if isinstance(brut, list):
        brut = {"ordre": brut}
    vues = brut.setdefault("vues", {})
    if largeurs is None:
        vues.pop(vue, None)
    else:
        vues[vue] = {"largeurs": {m: int(x) for m, x in largeurs.items() if m in MODULES_VUE},
                     "hauteurs": {m: int(x) for m, x in (hauteurs or {}).items() if m in MODULES_VUE and int(x) > 0},
                     "positions": {m: [int(x[0]), int(x[1])] for m, x in (positions or {}).items() if m in MODULES_VUE}}
    d[user] = brut
    _ecrire_dispos(d)


def lire_page(user: str) -> str:
    """Largeur de page choisie par l'utilisateur : « etendu » (toute la largeur de l'écran) ou « centre » (colonne de 1 320 px)."""
    pg = _lire_dispos().get("__page__", {}).get(user, DISPO_DEFAUT.get("page", "etendu"))
    return "centre" if pg == "centre" else "etendu"


def ecrire_page(user: str, mode: str):
    d = _lire_dispos()
    d.setdefault("__page__", {})[user] = mode
    _ecrire_dispos(d)


def ecrire_dispo(user: str, ordre: list | None, masques: list | None = None, couleurs: dict | None = None,
                 largeurs: dict | None = None, hauteurs: dict | None = None):
    d = _lire_dispos()
    if ordre is None:                    # « positions par défaut » : la disposition propre au compte est effacée de la base
        with _verrou_base, _base() as cx:
            cx.execute("DELETE FROM dispositions WHERE cle = ?", (user,))
        return
    else:
        ancien = d.get(user, {})
        d[user] = {"ordre": [m for m in ordre if m in MODULES_VUE],
                   "masques": [m for m in (masques or []) if m in MODULES_VUE],
                   "couleurs": {m: t for m, t in (couleurs or {}).items() if m in MODULES_VUE and t in THEMES and t != "ARDOISE"},
                   "largeurs": {m: int(v) for m, v in (largeurs or {}).items()
                                if m in MODULES_VUE and LARG_MIN <= int(v) <= 12 and int(v) != SPAN[m]},
                   "hauteurs": {m: int(v) for m, v in (hauteurs or {}).items() if m in MODULES_VUE and 1 <= int(v) <= HAUT_MAX},
                   "connus": list(MODULES_VUE)}
        if isinstance(ancien, dict):
            for cle in ("positions", "categories", "vues"):
                if ancien.get(cle):
                    d[user][cle] = ancien[cle]
    _ecrire_dispos(d)
S = f"{ident(SCHEMA)}.{ident(CFG.get('table_sessions', 'SESSIONS'))}"
D = f"{ident(SCHEMA)}.{ident(CFG.get('table_doclock', 'DOCLOCK'))}"
J = f"{ident(SCHEMA)}.{ident(CFG.get('table_sequenc', 'SEQUENC'))}"   # journaux (séquences de documents)
SL = f"{ident(SCHEMA)}.{ident(CFG.get('table_sessions_log', 'SESSIONS_LOG'))}"   # historique des connexions
MAX_ROWS = int(CFG.get("max_lignes", 5000))
HIDDEN = {c.upper() for c in CFG.get("colonnes_masquees",
                                     ["PASSWORD", "PASSWD", "PWD", "MOTDEPASSE", "MOT_DE_PASSE"])}
TABLES = [CFG.get("table_users", "USERS"), CFG.get("table_sessions", "SESSIONS"),
          CFG.get("table_doclock", "DOCLOCK"), CFG.get("table_sequenc", "SEQUENC"),
          CFG.get("table_sessions_log", "SESSIONS_LOG"), CFG.get("table_ctl", "CTL"),
          CFG.get("table_pieds_v", "PIEDS_V"), CFG.get("table_pieds_a", "PIEDS_A")]

MODULES = [  # (libellé, préfixe des colonnes _VISU / _MOD dans USERS)
    ("Stock", "STOCK"), ("Clients", "CLI"), ("Fournisseurs", "FOU"),
    ("Ventes", "VEN"), ("Achats", "ACH"), ("Tactile", "TACT"),
]

# --------------------------------------------------------------------------- connexion SQL Server


def pick_driver(cfg: dict | None = None) -> str:
    wanted = (cfg if cfg is not None else SQL_CFG).get("driver", "ODBC Driver 18 for SQL Server")
    installed = pyodbc.drivers()
    if wanted in installed:
        return wanted
    for d in ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
              "SQL Server Native Client 11.0", "SQL Server"]:
        if d in installed:
            return d
    raise RuntimeError("Aucun pilote ODBC SQL Server trouvé. Pilotes présents : "
                       + (", ".join(installed) or "aucun"))


def chaine_odbc(cfg: dict) -> str:
    driver = pick_driver(cfg)
    parts = [f"DRIVER={{{driver}}}", f"SERVER={cfg['serveur']}", f"DATABASE={cfg['base']}"]
    if str(cfg.get("auth_windows", False)).lower() in ("true", "1", "yes"):
        parts.append("Trusted_Connection=yes")
    else:
        pwd = str(cfg.get("mot_de_passe", "")).replace("}", "}}")
        parts += [f"UID={cfg.get('utilisateur', '')}", f"PWD={{{pwd}}}"]
    parts.append("APP=Sonde by QITO (lecture seule)")
    if driver.startswith("ODBC Driver"):
        parts.append(f"Encrypt={cfg.get('encrypt', 'yes')}")
        parts.append(f"TrustServerCertificate={cfg.get('trust_server_certificate', 'yes')}")
    parts.append("ApplicationIntent=ReadOnly")
    return ";".join(parts) + ";"


@st.cache_resource(show_spinner=False)
def get_engine():
    if DEMO:
        return None, "DÉMO · DONNÉES FICTIVES"
    driver = pick_driver()
    odbc = chaine_odbc(SQL_CFG)
    eng = create_engine(f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc)}",
                        pool_pre_ping=True, connect_args={"timeout": 10})
    return eng, driver


SQL_TRACE: dict[str, str] = {}   # dernière requête réussie par usage : affichée en mode disposition (bouton SQL)


def trace_sql(cle: str, sql: str, **params):
    """Garde le texte d'une requête, paramètres remplacés par leur valeur, pour l'afficher dans la page."""
    t = textwrap.dedent(sql).strip("\n")
    for k, v in params.items():
        t = t.replace(f":{k}", str(v) if isinstance(v, (int, float)) else f"'{v}'")
    SQL_TRACE[cle] = t


def query(sql: str, _cle: str | None = None, **params) -> pd.DataFrame:
    if DEMO:
        df = clean(sonde_demo.executer(sql, _cle, params))
        if _cle:
            trace_sql(_cle, sql, **params)
        return df
    eng, _ = get_engine()
    with eng.connect() as cn:
        df = clean(pd.read_sql(text(sql), cn, params=params))
    if _cle:
        trace_sql(_cle, sql, **params)
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Retire les colonnes masquées, supprime les espaces des CHAR, rend lisibles les binaires."""
    df = df[[c for c in df.columns if str(c).upper() not in HIDDEN]].copy()
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: v.hex() if isinstance(v, (bytes, bytearray))
                              else v.strip() if isinstance(v, str) else v)
    return df


def motif_sql(ex: Exception) -> str:
    """Cause d'une erreur SQL Server en quelques mots (affichée dans les modules qui ne peuvent pas se remplir)."""
    m = str(getattr(ex, "orig", ex) or ex)
    for motif, gabarit in ((r"Invalid column name '([^']+)'", "colonne {} absente"), (r"Nom de colonne non valide\s*:?\s*'([^']+)'", "colonne {} absente"),
                           (r"Invalid object name '([^']+)'", "table {} absente"), (r"Nom d'objet '([^']+)' non valide", "table {} absente"),
                           (r"permission was denied on the object '([^']+)'", "lecture de {} refusée"),
                           (r"autorisation .{0,20}refusée sur l'objet '([^']+)'", "lecture de {} refusée")):
        r = re.search(motif, m, re.I)
        if r:
            return gabarit.format(r.group(1).upper())
    if "18456" in m:
        return "connexion SQL refusée"
    if any(k in m for k in ("08001", "HYT00", "TCP Provider")):
        return "serveur SQL injoignable"
    return m.split("]")[-1].split("(SQL")[0].strip()[:90] or "erreur SQL"


def show_error(ex: Exception):
    msg = str(ex)
    st.error(f"Erreur SQL Server : {msg[:600]}")
    hints = []
    if "IM002" in msg or "Data source name not found" in msg:
        hints.append("Pilote ODBC absent ou mauvais nom (clé `driver`).")
    if "08001" in msg or "timeout" in msg.lower():
        hints.append("Serveur injoignable : vérifiez l'IP, le port 1433 et le pare-feu.")
    if "18456" in msg:
        hints.append("Identifiants refusés, ou authentification SQL désactivée sur le serveur.")
    if "208" in msg or "Invalid object name" in msg:
        hints.append("Nom de table ou de schéma différent : ajustez la section [mercator].")
    if "229" in msg or "permission was denied" in msg.lower():
        hints.append("Droits insuffisants : accordez SELECT sur cette table au compte de lecture.")
    for h in hints:
        st.caption("Astuce : " + h)


# --------------------------------------------------------------------------- requêtes métier


def duree(td) -> str:
    if pd.isna(td):
        return ""
    minutes = max(int(td.total_seconds() // 60), 0)
    j, reste = divmod(minutes, 1440)
    h, m = divmod(reste, 60)
    if j:
        return f"{j} J {h} H"
    if h:
        return f"{h} H {m:02d}"
    return f"{m} MIN"


def can_view_server_state() -> bool:
    """Sans VIEW SERVER STATE, sys.dm_exec_sessions ne montre que notre propre session :
    impossible alors de savoir si les SPID de Mercator sont encore vivants."""
    try:
        return bool(query("SELECT HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER STATE') AS ok").iloc[0, 0])
    except Exception:
        return False


def live_spids() -> pd.DataFrame | None:
    if not can_view_server_state():
        return None
    return query("""SELECT session_id AS SPID, host_name AS sql_machine
                    FROM sys.dm_exec_sessions WHERE is_user_process = 1""", _cle="spids")


def statut_sessions(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute la colonne Statut : Active / Inactive, ou Fantôme / SPID réutilisé si la
    permission VIEW SERVER STATE permet de comparer avec les sessions SQL réelles."""
    live = live_spids()
    if live is None:
        df["Statut"] = df["Inactif"].map(lambda x: "Inactive" if x else "Ouverte")
        return df
    df = df.merge(live, on="SPID", how="left")

    def st_(r):
        if pd.isna(r.get("sql_machine")):
            return "Fantôme (SPID absent)"
        hosts = {str(r["Machine"]).upper(), str(r["Machine2"]).upper()}
        if str(r["sql_machine"]).strip().upper() not in hosts:
            return "SPID réutilisé"
        return "Inactive" if r["Inactif"] else "Active"

    df["Statut"] = df.apply(st_, axis=1)
    return df


def age(df: pd.DataFrame, debut: str) -> pd.Series:
    """Durée entre une date de début et l'heure du serveur, tolérante aux valeurs vides."""
    fin = pd.to_datetime(df["maintenant"], errors="coerce")
    deb = pd.to_datetime(df[debut], errors="coerce")
    df[debut] = deb
    return (fin - deb).map(duree)


def get_sessions() -> pd.DataFrame:
    df = query(f"""
        SELECT TOP (:n)
               s.IDTY,
               COALESCE(NULLIF(RTRIM(u.NOM), ''), RTRIM(s.NOM)) AS Utilisateur,
               RTRIM(u.CODE)     AS Code,
               RTRIM(s.ID)       AS ID_user,
               RTRIM(s.MACHINE)  AS Machine,
               RTRIM(s.MACHINE2) AS Machine2,
               RTRIM(s.IP)       AS IP,
               s.MOMENT          AS Connecte_depuis,
               s.INACTIF         AS Inactif,
               s.COMPTA          AS Compta,
               s.GESCOM          AS Gescom,
               s.SPID,
               RTRIM(s.VERSIONS) AS Version,
               GETDATE()         AS maintenant
        FROM {S} s
        LEFT JOIN {U} u ON RTRIM(u.ID) = RTRIM(s.ID)
        ORDER BY s.MOMENT""", _cle="sessions", n=MAX_ROWS)
    df["Durée"] = age(df, "Connecte_depuis")
    return statut_sessions(df)


def get_locks() -> pd.DataFrame:
    """Verrous de DOCLOCK, reliés à la session (SPID → SESSIONS), à l'utilisateur (USERS) et au journal (SEQUENC) :
    l'identifiant du document contient le code journal (caractères 11 à 15) suivi du numéro."""
    # date et heure du document : pied de pièce PIEDS_V (ventes) / PIEDS_A (achats), même JOURNAL et même PIECE
    for essai in (dict(avec_journal=True, pieds=("V", "A")), dict(avec_journal=True, pieds=("V",)),
                  dict(avec_journal=True, pieds=())):
        try:
            return _locks(**essai)
        except Exception:
            continue
    return _locks(avec_journal=False)              # table SEQUENC absente ou non lisible : verrous sans journal


SENS_JOURNAL = {1: "VENTE", 2: "ACHAT", 7: "STOCK"}                       # SEQUENC.MODULE
NATURE_JOURNAL = {1: "FACTURE", 2: "LIVRAISON", 3: "COMMANDE", 4: "DEVIS"}  # SEQUENC.TYPE (ventes et achats)


@st.cache_data(ttl=3600, show_spinner=False)
def col_libelle_journal() -> str | None:
    """Colonne de SEQUENC qui porte le nom du journal, si elle existe."""
    cols = set(query("""SELECT UPPER(COLUMN_NAME) AS c FROM INFORMATION_SCHEMA.COLUMNS
                        WHERE TABLE_SCHEMA = :s AND TABLE_NAME = :t""",
                     s=SCHEMA, t=CFG.get("table_sequenc", "SEQUENC"))["c"])
    for c in ("LIBELLE", "LIBELLEF", "LIB", "INTITULE", "DESIGNATION", "NOM", "DESCRIPTION"):
        if c in cols:
            return c
    return None


def nature_journal(module, typ, journal, credit) -> tuple[str, str]:
    """(sens, nature) lisibles d'un journal : VENTE / ACHAT / STOCK et FACTURE, LIVRAISON, COMMANDE, DEVIS…"""
    if pd.isna(module):
        return "", ""
    module, typ = int(module), int(typ) if pd.notna(typ) else -1
    sens = SENS_JOURNAL.get(module, f"MODULE {module}")
    j = str(journal or "").upper()
    if module == 7:
        nature = "INVENTAIRE" if "INV" in j else "TRANSFERT" if "TR" in j else f"TYPE {typ}"
    else:
        nature = NATURE_JOURNAL.get(typ, f"TYPE {typ}")
        if typ == 1 and credit:
            nature = "NOTE DE CRÉDIT"
    return sens, nature


PV = f"{ident(SCHEMA)}.{ident(CFG.get('table_pieds_v', 'PIEDS_V'))}"   # pieds des documents de vente
PA = f"{ident(SCHEMA)}.{ident(CFG.get('table_pieds_a', 'PIEDS_A'))}"   # pieds des documents d'achat


def heure_doc(v) -> str:
    """HEURE de PIEDS_* (texte) → HH:MM."""
    t = str(v or "").strip()
    if not t or t.lower() == "nan":
        return ""
    chiffres = re.sub(r"\D", "", t)
    if ":" not in t and len(chiffres) in (4, 6):
        return f"{chiffres[:2]}:{chiffres[2:4]}"
    return t[:5]


def _locks(avec_journal: bool, pieds: tuple = ()) -> pd.DataFrame:
    lib = col_libelle_journal() if avec_journal else None
    jcols = ("RTRIM(j.JOURNAL) AS Journal, j.MODULE AS Module_journal, j.TYPE AS Type_journal, "
             "CAST(j.CREDIT AS int) AS Credit_journal, LTRIM(RTRIM(SUBSTRING(d.ident, 16, 60))) AS Numero, "
             + (f"RTRIM(j.{ident(lib)}) AS Libelle_journal, " if lib else "")
             if avec_journal else "")
    # ident = ID du document (10 car.) + JOURNAL (5 car.) + numéro, ex. « R3CNWU0SWG » + « 1Fact » + « 120014679 »
    jjoin = (f"LEFT JOIN {J} j ON j.JOURNAL = SUBSTRING(d.ident, 11, 5)" if avec_journal else "")
    if pieds:
        num = "TRY_CAST(LTRIM(RTRIM(SUBSTRING(d.ident, 16, 60))) AS numeric(18, 0))"
        src = " UNION ALL ".join(
            f"SELECT p.DATE AS dte, p.HEURE AS hre FROM {PV if x == 'V' else PA} p "
            f"WHERE j.MODULE = {1 if x == 'V' else 2} AND p.JOURNAL = j.JOURNAL AND p.PIECE = {num}" for x in pieds)
        jjoin += f"\n        OUTER APPLY (SELECT TOP 1 dte, hre FROM ({src}) x) pdoc"
        jcols += "pdoc.dte AS Date_doc, RTRIM(pdoc.hre) AS Heure_doc, "
    df = query(f"""
        SELECT TOP (:n)
               RTRIM(d.ident)   AS Document, {jcols}
               RTRIM(d.action)  AS Action,
               d.spid           AS SPID,
               COALESCE(NULLIF(RTRIM(u.NOM), ''), RTRIM(s.NOM)) AS Utilisateur,
               RTRIM(s.MACHINE) AS Machine,
               s.MOMENT         AS Session_depuis,
               CASE WHEN s.IDTY IS NULL THEN 1 ELSE 0 END AS Orphelin,
               GETDATE()        AS maintenant
        FROM {D} d
        OUTER APPLY (SELECT TOP 1 * FROM {S} s2 WHERE s2.SPID = d.spid ORDER BY s2.MOMENT DESC) s
        LEFT JOIN {U} u ON RTRIM(u.ID) = RTRIM(s.ID)
        {jjoin}
        ORDER BY s.MOMENT""", _cle="locks", n=MAX_ROWS)
    df["Durée session"] = age(df, "Session_depuis")
    if "Module_journal" in df:
        # verrous qui ne correspondent à aucun journal de SEQUENC (ex. « CMZER=… ») : pas des documents, on les écarte
        df = df[df["Journal"].fillna("").astype(str).str.strip() != ""].reset_index(drop=True)
        sn = [nature_journal(m, t, j, c) for m, t, j, c in
              zip(df["Module_journal"], df["Type_journal"], df["Journal"], df["Credit_journal"].fillna(0))]
        df["Sens"] = [a for a, _ in sn]
        df["Nature"] = [b for _, b in sn]
    if "Date_doc" in df:
        df["Heure_doc"] = df["Heure_doc"].map(heure_doc)
        df["Date_doc"] = pd.to_datetime(df["Date_doc"], errors="coerce")
    return df


def get_log() -> pd.DataFrame:
    """Historique des connexions (SESSIONS_LOG), relié à USERS par l'ID de l'utilisateur."""
    df = query(f"""
        SELECT TOP (:n)
               l.MOMENT AS Moment, RTRIM(l.CONNEXION) AS Evenement,
               COALESCE(NULLIF(RTRIM(u.NOM), ''), RTRIM(l.NOM)) AS Utilisateur, RTRIM(u.CODE) AS Code,
               RTRIM(l.MACHINE) AS Machine, RTRIM(l.MACHINE2) AS Machine2, l.SPID AS SPID,
               CAST(l.INACTIF AS bit) AS Inactif
        FROM {SL} l
        LEFT JOIN {U} u ON RTRIM(u.ID) = RTRIM(l.ID)
        ORDER BY l.MOMENT DESC""", n=MAX_ROWS)
    return df


SQL_LOG_H = f"""SELECT DATEPART(hour, MOMENT) AS h, COUNT(*) AS n FROM {SL}
WHERE UPPER(RTRIM(CONNEXION)) = 'ON' GROUP BY DATEPART(hour, MOMENT)"""
SQL_LOG_TOT = f"""SELECT MIN(MOMENT) AS debut, MAX(MOMENT) AS fin, COUNT(DISTINCT CAST(MOMENT AS date)) AS jours, COUNT(*) AS total
FROM {SL} WHERE UPPER(RTRIM(CONNEXION)) = 'ON'"""


@st.cache_data(ttl=300, show_spinner=False)
def get_log_heures() -> tuple[dict, dict]:
    """Connexions (CONNEXION = 'ON') de SESSIONS_LOG par heure de la journée, sur tout l'historique :
    ({heure: moyenne par jour}, {debut, fin, jours, total})."""
    par_h = query(SQL_LOG_H)
    tot = query(SQL_LOG_TOT).iloc[0].to_dict()
    jours = max(int(tot.get("jours") or 0), 1)
    return {int(r.h): float(r.n) / jours for r in par_h.itertuples()}, tot


PV_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_pieds_v', 'PIEDS_V'))}"
SQL_VENTES_JOUR = f"""SELECT j.TYPE AS type, CAST(j.CREDIT AS int) AS credit, COUNT(*) AS n,
       MAX(RTRIM(p.HEURE)) AS derniere
FROM {PV_J} p
JOIN {J} j ON j.JOURNAL = p.JOURNAL
WHERE p.DATE = CAST(GETDATE() AS date)
GROUP BY j.TYPE, j.CREDIT"""

SQL_ACTIFS = f"""WITH e AS (       -- utilisateur = nom enregistré dans l'historique ; durée = de chaque ON au OFF suivant du même poste
    SELECT RTRIM(NOM) AS nom, MOMENT, UPPER(RTRIM(CONNEXION)) AS c,
           LEAD(UPPER(RTRIM(CONNEXION))) OVER (PARTITION BY RTRIM(NOM), MACHINE, SPID ORDER BY MOMENT) AS c_suiv,
           LEAD(MOMENT) OVER (PARTITION BY RTRIM(NOM), MACHINE, SPID ORDER BY MOMENT) AS m_suiv
    FROM {SL})
SELECT TOP (8)
       e.nom AS Utilisateur,
       SUM(CASE WHEN e.c = 'ON' THEN 1 ELSE 0 END) AS connexions,
       SUM(CASE WHEN e.c = 'ON' AND e.c_suiv = 'OFF' AND DATEDIFF(minute, e.MOMENT, e.m_suiv) BETWEEN 0 AND 1440
                THEN DATEDIFF(minute, e.MOMENT, e.m_suiv) ELSE 0 END) AS minutes,
       MAX(e.MOMENT) AS derniere
FROM e
WHERE e.nom <> ''
GROUP BY e.nom
ORDER BY connexions DESC"""

SQL_CALENDRIER = f"""SELECT DATEDIFF(day, '19000101', MOMENT) % 7 AS jour,   -- 0 = lundi (le 1er janvier 1900 était un lundi)
       DATEPART(hour, MOMENT) AS h, COUNT(*) AS n,
       COUNT(DISTINCT CAST(MOMENT AS date)) AS jours
FROM {SL}
WHERE UPPER(RTRIM(CONNEXION)) = 'ON'
GROUP BY DATEDIFF(day, '19000101', MOMENT) % 7, DATEPART(hour, MOMENT)"""
SQL_CALENDRIER_J = f"""SELECT DATEDIFF(day, '19000101', MOMENT) % 7 AS jour, COUNT(DISTINCT CAST(MOMENT AS date)) AS jours
FROM {SL} WHERE UPPER(RTRIM(CONNEXION)) = 'ON'
GROUP BY DATEDIFF(day, '19000101', MOMENT) % 7"""


SQL_DEVIS = f"""-- derniers devis (journaux de type 4), les plus récents d'abord ; nom du client lu dans la table des clients
SELECT TOP (40) RTRIM(p.JOURNAL) AS journal, CAST(p.PIECE AS bigint) AS piece, p.DATE AS date_doc,
       __CLIENT__ AS client, DATEDIFF(day, p.DATE, GETDATE()) AS age,
       SUM(CASE WHEN p.DATE >= DATEADD(day, -30, CAST(GETDATE() AS date)) THEN 1 ELSE 0 END) OVER () AS total
FROM {PV_J} p
JOIN {J} j ON j.JOURNAL = p.JOURNAL
__JOINCLI__
WHERE j.TYPE = 4
ORDER BY p.DATE DESC, p.PIECE DESC"""


PA_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_pieds_a', 'PIEDS_A'))}"
SQL_ACT_V = f"""-- pièces de vente du jour
SELECT 'pi' AS genre, RTRIM(p.HEURE) AS heure, j.TYPE AS type, CAST(p.PIECE AS bigint) AS piece, 'V' AS sens,
       __CLIENT__ AS qui
FROM {PV_J} p JOIN {J} j ON j.JOURNAL = p.JOURNAL __JOINCLI__ WHERE p.DATE = CAST(GETDATE() AS date)"""
SQL_ACT_A = f"""-- pièces d'achat du jour
SELECT 'pi' AS genre, RTRIM(p.HEURE) AS heure, j.TYPE AS type, CAST(p.PIECE AS bigint) AS piece, 'A' AS sens, '' AS qui
FROM {PA_J} p JOIN {J} j ON j.JOURNAL = p.JOURNAL WHERE p.DATE = CAST(GETDATE() AS date)"""
SQL_ACT_L = f"""-- connexions et déconnexions du jour (historique)
SELECT CASE WHEN UPPER(RTRIM(CONNEXION)) = 'ON' THEN 'co' ELSE 'de' END AS genre, CONVERT(char(5), MOMENT, 108) AS heure,
       NULL AS type, NULL AS piece, NULL AS sens, RTRIM(NOM) AS qui
FROM {SL} WHERE MOMENT >= CAST(GETDATE() AS date)"""


def get_activite() -> pd.DataFrame:
    """Événements du jour : chaque source est lue à part (une table absente n'empêche pas les autres)."""
    parts, faits = [], []
    try:
        cli, jn = client_sql()
    except Exception:
        cli, jn = "''", ""
    for sql in (SQL_ACT_V.replace("__CLIENT__", cli).replace("__JOINCLI__", jn), SQL_ACT_A, SQL_ACT_L):
        try:
            parts.append(query(sql))
            faits.append(sql)
        except Exception:
            continue
    trace_sql("activite", "\n\n".join(faits) or "-- aucune source lisible")
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["genre", "heure", "type", "piece", "sens", "qui"])


@st.cache_data(ttl=3600, show_spinner=False)
def colonnes(table: str) -> set:
    """Colonnes d'une table Mercator (elles varient d'une version de Mercator à l'autre)."""
    df = query("SELECT UPPER(COLUMN_NAME) AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = :s AND TABLE_NAME = :t",
               s=SCHEMA, t=table)
    return set(df["c"])


def client_sql() -> tuple[str, str]:
    """Nom du client d'une pièce de vente : lu dans la table des clients de Mercator (CLI) quand elle est lisible,
    sinon le code client (ID_CLI). Renvoie (expression, jointure)."""
    cp = colonnes(CFG.get("table_pieds_v", "PIEDS_V"))
    if "ID_CLI" not in cp:
        return "''", ""
    # table des clients de Mercator : C_ID (lié à PIEDS_V.ID_CLI) et C_NOM
    for tcli in dict.fromkeys([CFG.get("table_clients", "CLI"), "CLI", "CLIENTS", "CLIENT"]):
        cc = colonnes(tcli)
        if "C_ID" in cc:
            nom = next((c for c in ("C_NOM", "C_NOM1", "C_RAISON") if c in cc), None)
            if nom:
                return (f"COALESCE(NULLIF(RTRIM(c.{nom}), ''), RTRIM(p.ID_CLI))",
                        f"LEFT JOIN {ident(SCHEMA)}.{ident(tcli)} c ON c.C_ID = p.ID_CLI")
    return "RTRIM(p.ID_CLI)", ""


def get_devis() -> pd.DataFrame:
    cp = colonnes(CFG.get("table_pieds_v", "PIEDS_V"))
    cj = colonnes(CFG.get("table_sequenc", "SEQUENC"))
    if not cp:
        raise RuntimeError("table PIEDS_V absente")
    for c in ("JOURNAL", "PIECE", "DATE"):
        if c not in cp:
            raise RuntimeError(f"colonne {c} absente de PIEDS_V")
    if not {"JOURNAL", "TYPE"} <= cj:
        raise RuntimeError("colonne TYPE ou JOURNAL absente de SEQUENC")
    cli, jn = client_sql()
    return query(SQL_DEVIS.replace("__CLIENT__", cli).replace("__JOINCLI__", jn), _cle="devis")


HC_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_hiscaiss', 'HISCAISS'))}"
# 24 · paiements annulés : quand un paiement est modifié ou un ticket supprimé, Mercator coche ANNULATION sur la ligne
# d'encaissement de HISCAISS et inscrit une nouvelle ligne. Pour chaque ticket (JOURNAL + PIECE) qui a au moins une
# annulation sur 30 jours, on reprend TOUS ses mouvements dans HISCAISS : ancien montant = encaissé avant la 1re contre-passation,
# nouveau montant = somme de tous les mouvements ; et on regarde si le ticket existe encore dans PIEDS_V.
SQL_FR_ANNUL = f"""-- tous les mouvements HISCAISS des tickets ayant une annulation sur 30 jours (40 tickets les plus récents)
WITH t AS (
  SELECT TOP (40) h.JOURNAL, h.PIECE, MAX(h.DATE) AS dernier, COUNT(*) OVER () AS n_tickets
  FROM {HC_J} h
  WHERE h.ANNULATION = 1 AND h.DATE >= DATEADD(day, -30, CAST(GETDATE() AS date))
  GROUP BY h.JOURNAL, h.PIECE
  ORDER BY MAX(h.DATE) DESC)
SELECT RTRIM(h.JOURNAL) AS journal, CAST(h.PIECE AS bigint) AS piece, h.DATE AS date_p, RTRIM(h.HEURE) AS heure,
       h.SOLDE AS montant, h.TYPE_PAIEM AS mode, __MODELIB__ AS mode_lib, CAST(h.ANNULATION AS int) AS annule, __USER__ AS utilisateur,
       RTRIM(h.MACHINE) AS machine, t.dernier, t.n_tickets,
       CASE WHEN EXISTS (SELECT 1 FROM {PV_J} p WHERE p.JOURNAL = h.JOURNAL AND p.PIECE = h.PIECE) THEN 0 ELSE 1 END AS ticket_absent
FROM {HC_J} h
JOIN t ON t.JOURNAL = h.JOURNAL AND t.PIECE = h.PIECE
__JOINPAIEM__
__JOINUSER__
ORDER BY t.dernier DESC, h.JOURNAL, h.PIECE, h.DATE, h.HEURE, h.ORDRE"""
# 25 · annulations par utilisateur : nombre, montant et part de ses encaissements, sur 30 jours
SQL_FR_USERS = f"""-- annulations de paiements par utilisateur (HISCAISS) sur 30 jours
SELECT TOP (12) __USER__ AS utilisateur,
       SUM(CASE WHEN h.ANNULATION = 1 THEN 1 ELSE 0 END) AS annulations,
       -SUM(CASE WHEN h.ANNULATION = 1 THEN h.SOLDE ELSE 0 END) AS montant,   -- montant contre-passé
       COUNT(*) AS paiements
FROM {HC_J} h
__JOINUSER__
WHERE h.DATE >= DATEADD(day, -30, CAST(GETDATE() AS date))
GROUP BY __USER__
HAVING SUM(CASE WHEN h.ANNULATION = 1 THEN 1 ELSE 0 END) > 0
ORDER BY annulations DESC, montant DESC"""


def fr_jours() -> int:
    """Période d'analyse de l'onglet FRAUDES : 30 jours (…/?fr_jours=N pour une vérification ponctuelle, 1 à 3650)."""
    try:
        return max(1, min(3650, int(st.query_params.get("fr_jours", 30))))
    except Exception:
        return 30


def get_fraudes() -> dict:
    """Données de l'onglet FRAUDES (modules 24 et 25), lues dans HISCAISS."""
    ch = colonnes(CFG.get("table_hiscaiss", "HISCAISS"))
    if not ch:
        raise RuntimeError("table HISCAISS absente")
    for c in ("ANNULATION", "DATE", "JOURNAL", "PIECE", "SOLDE"):
        if c not in ch:
            raise RuntimeError(f"colonne {c} absente de HISCAISS")
    cu = colonnes(CFG.get("table_users", "USERS"))
    if "ID_USER" in ch and {"ID", "NOM"} <= cu:
        usr, jn = "COALESCE(NULLIF(RTRIM(u.NOM), ''), RTRIM(h.ID_USER))", f"LEFT JOIN {U} u ON u.ID = h.ID_USER"
    elif "ID_USER" in ch:
        usr, jn = "RTRIM(h.ID_USER)", ""
    else:
        usr, jn = "'?'", ""
    sql = lambda q: q.replace("__USER__", usr).replace("__JOINUSER__", jn)
    if "MACHINE" not in ch:
        q1 = sql(SQL_FR_ANNUL).replace("RTRIM(h.MACHINE)", "''")
    else:
        q1 = sql(SQL_FR_ANNUL)
    if "HEURE" not in ch:
        q1 = q1.replace("RTRIM(h.HEURE)", "''").replace(", h.HEURE,", ",")
    if "ORDRE" not in ch:
        q1 = q1.replace(", h.ORDRE", "")
    # libellé du mode de paiement : table PAIEM (NTYPE = HISCAISS.TYPE_PAIEM, libellé LIBELLE_F)
    cpm = colonnes(CFG.get("table_paiem", "PAIEM"))
    if "TYPE_PAIEM" in ch and {"NTYPE", "LIBELLE_F"} <= cpm:
        PM_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_paiem', 'PAIEM'))}"
        q1 = q1.replace("__MODELIB__", "RTRIM(pm.LIBELLE_F)").replace("__JOINPAIEM__", f"LEFT JOIN {PM_J} pm ON pm.NTYPE = h.TYPE_PAIEM")
    else:
        q1 = q1.replace("__MODELIB__", "CAST(NULL AS varchar(40))").replace("__JOINPAIEM__", "")
    if "TYPE_PAIEM" not in ch:
        q1 = q1.replace("h.TYPE_PAIEM", "NULL")
    j = fr_jours()
    q1, q2 = (q.replace("DATEADD(day, -30,", f"DATEADD(day, -{j},") for q in (q1, sql(SQL_FR_USERS)))
    return {"annul": query(q1, _cle="fraudes"), "users": query(q2, _cle="fraudes_u")}


ST_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_stock', 'STOCK'))}"
LV_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_lignes_v', 'LIGNES_V'))}"
# lignes de vente prises en compte : factures et livraisons (pas les devis, commandes ni notes de crédit), 30 derniers jours,
# quantité et prix positifs, avec un article
_FROM_LV = f"""FROM {LV_J} l
JOIN {PV_J} p ON p.JOURNAL = l.JOURNAL AND p.PIECE = l.PIECE
JOIN {J} j ON j.JOURNAL = p.JOURNAL
__JOINUSER__
WHERE p.DATE >= DATEADD(day, -30, CAST(GETDATE() AS date)) AND j.TYPE IN (1, 2) AND ISNULL(j.CREDIT, 0) = 0
  AND l.Q > 0 AND l.PU > 0 AND RTRIM(l.ID_ARTICLE) <> ''"""
_JOIN_ST = f"LEFT JOIN {ST_J} s ON s.S_ID = l.ID_ARTICLE"
_FROM_LV_ST = _FROM_LV.replace("__JOINUSER__", _JOIN_ST + chr(10) + "__JOINUSER__")
# 26 · prix anormaux : prix unitaire baissé sous le prix de l'article (tarif standard, sans promotion, même unité),
# vente nette sous le prix d'achat (S_PRA de la ligne) ou prix forcé à la main (CHANGE_PU)
SQL_FR_PRIX = f"""-- lignes de vente à prix anormal sur 30 jours (LIGNES_V, PIEDS_V, STOCK)
WITH x AS (
  SELECT RTRIM(p.JOURNAL) AS journal, CAST(p.PIECE AS bigint) AS piece, p.DATE AS date_p, __USER__ AS utilisateur,
         RTRIM(l.ID_ARTICLE) AS article, RTRIM(l.DESIGNATIO) AS designation, l.Q AS q, l.PU AS pu, ISNULL(l.REMISE, 0) AS remise,
         l.PU * (1 - ISNULL(l.REMISE, 0) / 100.0) AS pu_net, s.S_PRIX_HT AS prix_art, l.S_PRA AS pra,
         CAST(ISNULL(l.CHANGE_PU, 0) AS int) AS force_pu,
         CASE WHEN ISNULL(l.tarif, 0) = 0 AND ISNULL(RTRIM(l.id_promo), '') = '' AND ABS(ISNULL(l.COEF_U, 1) - 1) < 0.0001
                   AND s.S_PRIX_HT > 0 AND l.PU < s.S_PRIX_HT * 0.99 THEN 1 ELSE 0 END AS sous_art,
         CASE WHEN l.S_PRA > 0 AND l.PU * (1 - ISNULL(l.REMISE, 0) / 100.0) < l.S_PRA THEN 1 ELSE 0 END AS sous_pra
  {_FROM_LV_ST})
SELECT TOP (60) *,
       SUM(sous_art) OVER () AS n_art, SUM(sous_pra) OVER () AS n_pra, SUM(force_pu) OVER () AS n_force,
       SUM(CASE WHEN sous_pra = 1 THEN (pra - pu_net) * q ELSE 0 END) OVER () AS perte
FROM x
WHERE sous_art = 1 OR sous_pra = 1 OR force_pu = 1
ORDER BY date_p DESC, piece DESC"""
# ---------------------------------------------------------------- 29 · AUDITING
# Mercator journalise lui-même chaque champ modifié dans sa table AUDITING : table, enregistrement (ROWID), champ (COLNAME),
# action (INSERT / UPDATE / DELETE), utilisateur, ancienne et nouvelle valeur, moment. On lit les 7 derniers jours.
AUD_J = f"{ident(SCHEMA)}.{ident(CFG.get('table_auditing', 'AUDITING'))}"
# libellé lisible de l'enregistrement modifié, pour les tables connues : (colonne clé, expression du libellé)
AUD_LIB = {"CLI": ("C_ID", "RTRIM(C_NOM)"), "FOU": ("F_ID", "RTRIM(F_NOM)"), "STOCK": ("S_ID", "RTRIM(S_MODELE)"),
           "USERS": ("ID", "RTRIM(NOM)"),
           "PIEDS_V": ("ID", "RTRIM(JOURNAL) + ' ' + CAST(CAST(PIECE AS bigint) AS varchar(20))"),
           "PIEDS_A": ("ID", "RTRIM(JOURNAL) + ' ' + CAST(CAST(PIECE AS bigint) AS varchar(20))"),
           "LIGNES_V": ("ID", "RTRIM(JOURNAL) + ' ' + CAST(CAST(PIECE AS bigint) AS varchar(20)) + ' · ' + RTRIM(ID_ARTICLE)"),
           "LIGNES_A": ("ID", "RTRIM(JOURNAL) + ' ' + CAST(CAST(PIECE AS bigint) AS varchar(20)) + ' · ' + RTRIM(ID_ARTICLE)"),
           "HISCAISS": ("ID", "RTRIM(JOURNAL) + ' ' + CAST(CAST(PIECE AS bigint) AS varchar(20))")}


def aud_jours() -> int:
    """Période de l'onglet AUDITING : 7 jours (…/?aud_jours=N pour une vérification ponctuelle, 1 à 3650)."""
    try:
        return max(1, min(3650, int(st.query_params.get("aud_jours", 7))))
    except Exception:
        return 7


@st.cache_data(ttl=60, show_spinner=False)
def _get_audit(jours: int) -> dict:
    debut = f"DATEADD(day, -{jours - 1}, CAST(GETDATE() AS date))"
    avant = f"DATEADD(day, -{2 * jours - 1}, CAST(GETDATE() AS date))"
    q_agr = f"""-- AUDITING : champs modifiés par jour (période et période précédente), par heure, par utilisateur et par table
SELECT 'j' AS genre, CONVERT(varchar(10), CAST(MOMENT AS date), 23) AS k, CAST(NULL AS varchar(19)) AS x, COUNT(*) AS n
FROM {AUD_J} WHERE MOMENT >= {avant} GROUP BY CAST(MOMENT AS date)
UNION ALL
SELECT 'h', CAST(DATEPART(hour, MOMENT) AS varchar(2)), NULL, COUNT(*) FROM {AUD_J} WHERE MOMENT >= {debut} GROUP BY DATEPART(hour, MOMENT)
UNION ALL
SELECT 'u', ISNULL(NULLIF(RTRIM(USERNAME), ''), '?'), NULL, COUNT(*) FROM {AUD_J} WHERE MOMENT >= {debut} GROUP BY ISNULL(NULLIF(RTRIM(USERNAME), ''), '?')
UNION ALL
SELECT 't', RTRIM(TABLENAME), CONVERT(varchar(19), MAX(MOMENT), 120), COUNT(*) FROM {AUD_J} WHERE MOMENT >= {debut} GROUP BY RTRIM(TABLENAME)"""
    q_det = f"""-- AUDITING : derniers champs modifiés de chaque table (200 par table)
WITH r AS (
  SELECT RTRIM(TABLENAME) AS t, RTRIM(ROWID) AS rowid, RTRIM(COLNAME) AS champ, UPPER(RTRIM(ACTION)) AS action,
         ISNULL(NULLIF(RTRIM(USERNAME), ''), RTRIM(USER_ID)) AS utilisateur, OLDVALUE AS avant, NEWVALUE AS apres, MOMENT AS quand,
         ROW_NUMBER() OVER (PARTITION BY RTRIM(TABLENAME) ORDER BY MOMENT DESC, IDTY DESC) AS rn
  FROM {AUD_J} WHERE MOMENT >= {debut})
SELECT * FROM r WHERE rn <= 200 ORDER BY t, quand DESC"""
    agr, det = query(q_agr, _cle="audit"), query(q_det, _cle="audit_d")
    # libellés des enregistrements (nom du client, pièce…) pour les tables connues
    libs = {}
    for t, ids in det.groupby("t")["rowid"]:
        if t not in AUD_LIB:
            continue
        cle, expr = AUD_LIB[t]
        cols = colonnes(t)
        if cle not in cols:
            continue
        vals = [v for v in dict.fromkeys(ids.dropna().astype(str)) if v][:300]
        if not vals:
            continue
        try:
            params = {f"p{i}": v for i, v in enumerate(vals)}
            df = query(f"SELECT RTRIM({cle}) AS k, {expr} AS l FROM {ident(SCHEMA)}.{ident(t)} WHERE {cle} IN ({', '.join(':' + k for k in params)})", **params)
            libs.update({(t, str(k)): str(l) for k, l in zip(df["k"], df["l"]) if l})
        except Exception:
            pass
    return {"agr": agr, "det": det, "libs": libs}


def get_audit() -> dict:
    if "TABLENAME" not in colonnes(CFG.get("table_auditing", "AUDITING")):
        raise RuntimeError("table AUDITING absente")
    return {**_get_audit(aud_jours()), "jours": aud_jours()}


def get_prix() -> dict:
    """Données du module 26 (prix anormaux)."""
    cl = colonnes(CFG.get("table_lignes_v", "LIGNES_V"))
    if not cl:
        raise RuntimeError("table LIGNES_V absente")
    for c in ("ID_ARTICLE", "PU", "Q", "REMISE", "TOTAL"):
        if c not in cl:
            raise RuntimeError(f"colonne {c} absente de LIGNES_V")
    cp = colonnes(CFG.get("table_pieds_v", "PIEDS_V"))
    cu = colonnes(CFG.get("table_users", "USERS"))
    if "ID_USER" in cp and {"ID", "NOM"} <= cu:
        usr, jn = "COALESCE(NULLIF(RTRIM(u.NOM), ''), RTRIM(p.ID_USER))", f"LEFT JOIN {U} u ON u.ID = p.ID_USER"
    elif "ID_USER" in cp:
        usr, jn = "RTRIM(p.ID_USER)", ""
    else:
        usr, jn = "'?'", ""
    fx = lambda q: q.replace("__USER__", usr).replace("__JOINUSER__", jn)
    q1 = fx(SQL_FR_PRIX)
    # colonnes propres à certaines versions de Mercator : neutralisées si absentes
    for col, rem in (("S_PRA", ("l.S_PRA", "CAST(NULL AS float)")), ("CHANGE_PU", ("ISNULL(l.CHANGE_PU, 0)", "0")),
                     ("TARIF", ("ISNULL(l.tarif, 0)", "0")), ("ID_PROMO", ("ISNULL(RTRIM(l.id_promo), '')", "''")),
                     ("COEF_U", ("ISNULL(l.COEF_U, 1)", "1")), ("DESIGNATIO", ("RTRIM(l.DESIGNATIO)", "''"))):
        if col not in cl:
            q1 = q1.replace(rem[0], rem[1])
    if "S_PRIX_HT" not in colonnes(CFG.get("table_stock", "STOCK")):
        q1 = q1.replace("s.S_PRIX_HT", "CAST(NULL AS float)").replace(_JOIN_ST + chr(10), "")
    j = fr_jours()
    q1 = q1.replace("DATEADD(day, -30,", f"DATEADD(day, -{j},")
    return {"lignes": query(q1, _cle="prix")}


def get_ventes_jour() -> pd.DataFrame:
    return query(SQL_VENTES_JOUR, _cle="ventes")


@st.cache_data(ttl=300, show_spinner=False)
def get_actifs(sql: str = SQL_ACTIFS) -> pd.DataFrame:      # la requête en paramètre : le cache se renouvelle si elle change
    return query(sql)


@st.cache_data(ttl=300, show_spinner=False)
def get_calendrier(sql: str = SQL_CALENDRIER, sql_j: str = SQL_CALENDRIER_J) -> tuple[pd.DataFrame, pd.DataFrame]:
    return query(sql), query(sql_j)


_HEXA = re.compile(r"^[0-9A-F]{6,}$")
_CODE = re.compile(r"^[A-Z0-9_.\-]+$")


def libelle_lisible(lib: str, nom: str, champ: str) -> bool:
    """Un libellé est lisible s'il n'est pas vide, n'est pas l'identifiant ou le champ lui-même,
    et ne ressemble pas à un code (hexadécimal, MAJUSCULES_AVEC_TIRETS…)."""
    t = (lib or "").strip()
    if not t or t.lower() in ("nan", "none") or t.upper() in ((nom or "").strip().upper(), (champ or "").strip().upper()):
        return False
    if _HEXA.match(t.upper()) or (_CODE.match(t) and (" " not in t)):
        return False
    return sum(ch.isalpha() for ch in t) >= 3



def synthese_niv(ge: bool = True, restreints: bool = True) -> dict:
    """Module 16 : une carte par utilisateur (anneau d'accès, présence, contrôles bloqués au clic)."""
    ctl, nu = get_niveaux(SQL_CTL, SQL_NIV_USERS)
    ctl = ctl.copy(); nu = nu.copy()
    for c in ("Niveau_voir", "Niveau_modifier"):
        ctl[c] = pd.to_numeric(ctl[c], errors="coerce").fillna(0).astype(int)
    nu["Niveau"] = pd.to_numeric(nu["Niveau"], errors="coerce").fillna(0).astype(int)
    nu["Nom"] = nu["Nom"].fillna("").astype(str).str.strip()
    peut = (lambda nv, nc: nv >= nc) if ge else (lambda nv, nc: nv <= nc)
    cs = ctl[(ctl["Niveau_voir"] > 0) | (ctl["Niveau_modifier"] > 0)] if restreints else ctl
    synth = nu.copy()
    synth["Voit"] = synth["Niveau"].map(lambda n: int(sum(peut(n, x) for x in cs["Niveau_voir"])))
    synth["Modifie"] = synth["Niveau"].map(lambda n: int(sum(peut(n, x) for x in cs["Niveau_modifier"])))
    # bloqué = l'utilisateur ne peut pas voir le champ, ou ne peut pas le modifier
    synth["Bloqués"] = synth["Niveau"].map(lambda n: int(sum(not peut(n, v) or not peut(n, m)
                                                              for v, m in zip(cs["Niveau_voir"], cs["Niveau_modifier"]))))
    f = synth.sort_values(["Niveau", "Nom"], ascending=[False, True])
    # une carte par utilisateur : anneau d'accès (cuivre = accès complet, rouge = bloqué), niveau au centre
    tot = max(len(cs), 1)
    # présence : sessions ouvertes (hors fantômes), par ID utilisateur — active l'emporte sur en veille
    presence: dict[str, tuple[str, str, str]] = {}
    try:
        for r in get_sessions().itertuples():
            if str(r.Statut).startswith(("Fant", "SPID")):
                continue
            etat = "veille" if r.Inactif else "actif"
            # clé par ID et par nom : SESSIONS.ID ne correspond pas toujours à USERS.ID
            for k in (str(r.ID_user or "").strip(), "N:" + str(r.Utilisateur or "").strip().upper()):
                if k and k != "N:" and (k not in presence or (presence[k][0] == "veille" and etat == "actif")):
                    presence[k] = (etat, str(r.Machine or ""), str(r.Durée or ""))
    except Exception:
        pass
    # contrôles restreints, pré-calculés une fois par niveau (les utilisateurs d'un même niveau partagent la liste)
    cs_l = list(zip(cs["Libelle"].astype(str), cs["Module"].astype(str), cs["Controle"].astype(str),
                    cs["Page"].astype(str), cs["Niveau_voir"], cs["Niveau_modifier"],
                    cs["Source"].fillna("").astype(str).str.strip()))
    bloq_cache: dict[int, str] = {}
    def liste_bloques(nv: int) -> str:
        if nv not in bloq_cache:
            its = []
            for lib, mod, nom, page, v, m, src in sorted(cs_l, key=lambda x: (peut(nv, x[4]), x[1], x[0])):
                pv, pm = peut(nv, v), peut(nv, m)
                if pv and pm:
                    continue
                champ = src if src and src.lower() not in ("nan", "none") else nom
                oeil = (f'<span class="nv-ic{" nv-x" if not pv else ""}" title="niveau requis pour voir : {int(v)}">'
                        f'<svg viewBox="0 0 24 24"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'
                        f'{"<path d=\"M3 3l18 18\"/>" if not pv else ""}</svg>{int(v)}</span>')
                crayon = (f'<span class="nv-ic{" nv-x" if not pm else ""}" title="niveau requis pour modifier : {int(m)}">'
                          f'<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16v4z"/>'
                          f'{"<path d=\"M3 3l18 18\"/>" if not pm else ""}</svg>{int(m)}</span>')
                if libelle_lisible(lib, nom, champ):
                    tete, sous = f'<b>{e(lib)}</b>', f'<code>{e(champ)}</code>'
                else:
                    tete, sous = f'<b class="nv-cc">{e(champ)}</b>', ''
                its.append(f'<li class="{"nv-li-inv" if not pv else "nv-li-ro"}" title="{"Invisible" if not pv else "Lecture seule"} · {e(mod)} · {e(nom)} · page {e(page)}">'
                           f'<div class="nv-lh">{tete}<span class="nv-ics">{oeil}{crayon}</span></div>{sous}'
                           f'<small>{e(mod.strip(".").upper())} · PAGE {e(page)}</small></li>')
            bloq_cache[nv] = ('<ul class="nv-bl">' + "".join(its) + '</ul>') if its else '<div class="nv-ok">Aucun contrôle bloqué : accès total.</div>'
        return bloq_cache[nv]
    def carte_niv(r) -> str:
        b = int(r.Bloqués)
        rr, circ = 21, 2 * math.pi * 21
        ok = (tot - b) / tot
        anneau = (f'<svg width="56" height="56" viewBox="0 0 54 54" aria-hidden="true" style="flex:none;overflow:visible">'
                  f'<circle cx="27" cy="27" r="{rr}" fill="none" stroke="{LN}" stroke-width="6"/>'
                  f'<circle cx="27" cy="27" r="{rr}" fill="none" stroke="{AC}" stroke-width="6" stroke-dasharray="{circ * ok:.1f} {circ:.1f}" transform="rotate(-90 27 27)"/>'
                  + (f'<circle cx="27" cy="27" r="{rr}" fill="none" stroke="#5A2E33" stroke-width="6" stroke-dasharray="{circ * (1 - ok):.1f} {circ:.1f}" '
                     f'stroke-dashoffset="{-circ * ok:.1f}" transform="rotate(-90 27 27)"/>' if b else "")
                  + f'<text x="27" y="31" text-anchor="middle" fill="{TX}" font-family="Michroma,sans-serif" font-size="11">{int(r.Niveau)}</text>##PASTILLE##</svg>')
        pr = presence.get(str(r.ID or "").strip()) or presence.get("N:" + str(r.Nom or "").strip().upper())
        etat = pr[0] if pr else "off"
        pc_svg = ('<svg width="11" height="10" viewBox="0 0 24 22" fill="none" stroke="currentColor" stroke-width="2.2" '
                  'style="vertical-align:-1px;margin-right:3px" aria-hidden="true"><rect x="2" y="2" width="20" height="13"/><path d="M8 20h8M12 15v5"/></svg>')
        if pr:
            co = (f'<span class="nv-pc nv-{etat}" title="{"Connecté" if etat == "actif" else "En veille"} depuis {e(pr[2])}">'
                  f'{pc_svg}{e(pr[1]) or "poste"} · {e(pr[2])}{" · veille" if etat == "veille" else ""}</span>')
        else:
            co = '<span class="nv-pc nv-off">hors ligne</span>'
        n_inv = sum(not peut(int(r.Niveau), x[4]) for x in cs_l)
        pc_col = {"actif": "#3FD08A", "veille": "#E8B54A", "off": "#5A6573"}[etat]
        past = (f'<circle cx="47" cy="47" r="7" fill="{pc_col}" stroke="{SF}" stroke-width="3"/>'
                + (f'<circle class="nv-onde" cx="47" cy="47" r="7" fill="none" stroke="{pc_col}" stroke-width="1.5"/>' if etat == "actif" else ""))
        anneau = anneau.replace("##PASTILLE##", past)
        return (f'<details class="nv-c{" nv-b" if b else ""} nv-e-{etat}" data-nom="{e(str(r.Nom).upper())}" data-niv="{int(r.Niveau)}" '
                f'data-co="{ {"actif": 0, "veille": 1, "off": 2}[etat]}"><summary>{anneau}'
                f'<div class="nv-tx"><b>{e(r.Nom)}</b>'
                f'<span>voit {int(r.Voit)} · modifie {int(r.Modifie)}</span>'
                f'<strong>{f"{b} BLOQUÉ" + ("S" if b > 1 else "") if b else "ACCÈS TOTAL"}</strong>{co}</div></summary>'
                f'<div class="nv-dos"><div class="nv-dh"><span>CONTRÔLES BLOQUÉS · NIVEAU {int(r.Niveau)}</span>'
                f'<span><b class="nv-inv">{n_inv} invisibles</b> · <b class="nv-ro">{b - n_inv} en lecture seule</b></span></div>'
                f'{liste_bloques(int(r.Niveau))}</div></details>')
    css = f"""<style>
.nv-g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px;margin:6px 0 12px;grid-auto-flow:dense}}
.nv-c{{background:#ffffff0a;border-left:3px solid {AC};{CLIP}min-width:0;perspective:1200px}}
.nv-c.nv-b{{border-left-color:{WA}}}
.nv-c>summary{{list-style:none;cursor:pointer;display:flex;gap:12px;align-items:center;padding:12px 14px;position:relative;overflow:hidden}}
.nv-c>summary::-webkit-details-marker{{display:none}}
.nv-c>summary::after{{content:"";position:absolute;inset:0;background:#fff;opacity:0;pointer-events:none}}
.nv-c>summary:hover::after{{animation:nvflash .45s ease-out}}
@keyframes nvflash{{0%{{opacity:0}}18%{{opacity:.55}}100%{{opacity:0}}}}
.nv-tx{{display:flex;flex-direction:column;gap:3px;min-width:0;flex:1}}
.nv-tx b{{font-family:{FB};font-size:15px;color:{TX};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.nv-tx span{{font-family:{FB};font-size:13px;color:{MU}}}
.nv-tx strong{{white-space:nowrap;font-family:{FH};font-size:10px;font-weight:700;letter-spacing:.12em;color:{AC}}}
.nv-b .nv-tx strong{{color:{WA}}}
.nv-tx .nv-pc{{font-family:{FB};font-size:12px;font-weight:500;color:{MU};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.nv-tx .nv-actif{{color:#3FD08A}} .nv-tx .nv-veille{{color:#E8B54A}}
.nv-c.nv-e-off:not([open]){{filter:saturate(.35);transition:filter .2s}}
.nv-c.nv-e-off:not([open])>summary>*{{opacity:.72;transition:opacity .2s}}
.nv-c.nv-e-off:not([open]):hover{{filter:none}}
.nv-c.nv-e-off:not([open]):hover>summary>*{{opacity:1}}
.nv-onde{{transform-box:fill-box;transform-origin:center;animation:nvonde 1.8s ease-out infinite}}
@keyframes nvonde{{0%{{transform:scale(1);opacity:.7}}100%{{transform:scale(1.9);opacity:0}}}}
.nv-c[open]{{grid-column:1/-1;animation:nvflip .5s cubic-bezier(.2,.8,.2,1);transform-origin:50% 0}}
@keyframes nvflip{{0%{{transform:perspective(1200px) rotateX(-80deg) scale(.9);opacity:.2}}60%{{opacity:1}}100%{{transform:none}}}}
.nv-c[open]>summary{{border-bottom:1px solid {LN}}}
.nv-dos{{padding:10px 16px 16px}}
.nv-dh{{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:10px;font-family:{FH};font-size:9px;letter-spacing:.16em;color:{MU}}}
.nv-dh b{{font-weight:700}}
.nv-bl{{list-style:none;margin:0;padding:0 4px 0 0;display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:8px;max-height:420px;overflow-y:auto}}
.nv-bl li{{display:flex;flex-direction:column;gap:4px;padding:10px 12px;background:#ffffff08;border-top:2px solid {AC};margin:0;min-width:0}}
.nv-bl li.nv-li-inv{{border-top-color:{WA}}}
.nv-lh{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}}
.nv-bl b{{font-family:{FB};font-size:14.5px;color:{TX};font-weight:600;line-height:1.2;min-width:0;overflow:hidden;text-overflow:ellipsis}}
.nv-bl b.nv-cc{{font-family:ui-monospace,Consolas,monospace;font-size:13.5px;font-weight:700;letter-spacing:.02em}}
.nv-ics{{display:flex;gap:10px;flex:none}}
.nv-ic{{display:flex;align-items:center;gap:4px;font-family:{FB};font-size:12px;font-weight:600;color:{MU}}}
.nv-ic svg{{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:2}}
.nv-ic.nv-x{{color:{WA}}}
.nv-bl code{{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:{AC};background:none;padding:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.nv-bl small{{font-family:{FH};font-size:7.5px;letter-spacing:.14em;color:{MU}}}
.nv-inv{{color:{WA}}} i.nv-inv{{background:{WA}22;color:{WA}}}
.nv-ro{{color:{AC}}} i.nv-ro{{background:{AC}22;color:{AC}}}
.nv-ok{{font-family:{FB};font-size:14px;color:{AC}}}
/* barre des filtres (proposition 4) : onglets soulignés — texte seul, choix actif blanc souligné de cuivre, tri calé à droite */
.nv-barre{{display:flex;align-items:flex-end;gap:34px;flex-wrap:wrap;border-bottom:1px solid {LN};margin:2px 0 12px}}
.nv-tri{{display:flex;flex-direction:column;gap:4px;margin:0}}
.nv-tri>span:first-child{{font-family:{FH};font-size:8px;letter-spacing:.18em;color:#5A6573}}
.nv-tri .nv-s{{display:flex;gap:18px}}
.nv-tri :is([data-tri],[data-niv-opt]){{cursor:pointer;user-select:none;position:relative;font-family:{FH};font-size:9px;font-weight:700;letter-spacing:.14em;
  color:{MU};padding:6px 0 9px;transition:color .2s}}
.nv-tri :is([data-tri],[data-niv-opt])::after{{content:"";position:absolute;left:0;right:0;bottom:-1px;height:3px;background:{AC};
  transform:scaleX(0);transition:transform .22s cubic-bezier(.2,.7,.2,1)}}
.nv-tri :is([data-tri],[data-niv-opt]):hover, .nv-tri :is([data-tri],[data-niv-opt]).on{{color:{TX}}}
.nv-tri :is([data-tri],[data-niv-opt]).on::after{{transform:scaleX(1)}}
.nv-tri :is([data-tri],[data-niv-opt]):focus-visible{{outline:1px solid {AC};outline-offset:2px}}
.nv-barre .nv-tri:last-child{{margin-left:auto}}
</style>"""
    opt = lambda val, lab, on, t: (f'<span data-niv-opt="{val}" role="button" tabindex="0" title="{t}"{" class=\"on\"" if on else ""}>{lab}</span>')
    barre = (f'<div class="nv-barre"><div class="nv-tri nv-opts"><span>RÈGLE</span><div class="nv-s">'
             + opt("ge", "UTIL. ≥ CTL", ge, "Niveau de l’utilisateur ≥ niveau du contrôle")
             + opt("le", "UTIL. ≤ CTL", not ge, "Niveau de l’utilisateur ≤ niveau du contrôle") + '</div></div>'
             f'<div class="nv-tri nv-opts"><span>CONTRÔLES</span><div class="nv-s">'
             + opt("restr", "RESTREINTS", restreints, "Seulement les contrôles restreints (niveau > 0)")
             + opt("tous", "TOUS", not restreints, "Tous les contrôles") + '</div></div>'
             '<div class="nv-tri"><span>TRIER PAR</span><div class="nv-s"><span data-tri="co" role="button" tabindex="0">CONNECTÉS</span>'
             '<span data-tri="niv" role="button" tabindex="0">NIVEAU</span><span data-tri="nom" role="button" tabindex="0">A → Z</span></div></div></div>')
    return {"html": css + barre + '<div class="nv-g">' + "".join(carte_niv(r) for r in f.itertuples()) + '</div>',
            "n": len(f), "bloques": int((f["Bloqués"] > 0).sum())}



# temps de chargement de chaque source de données (ms), affiché sur chaque module en mode disposition
TEMPS: dict = {}


def chrono(cle: str, f):
    t = time.perf_counter()
    try:
        return f()
    finally:
        TEMPS[cle] = (time.perf_counter() - t) * 1000


# module(s) qui utilisent chaque source : une source dont tous les modules sont masqués n'est pas interrogée
SOURCES_MOD = {"ventes": {"m07"}, "devis": {"m11"}, "activite": {"m12"}, "actifs": {"m08"}, "calendrier": {"m10"},
               "niveaux": {"m15"}, "base": {"m19", "m21"}, "histo": {"m17"}, "niv_users": {"m16"},
               "alertes": {"m13", "m14", "m17", "m30"}, "log": {"m06"}, "fraudes": {"m24", "m25"}, "prix": {"m26"}, "audit": {"m29"}}


def donnees_modules(besoin: set | None = None, alertes: bool = False) -> tuple[dict, tuple | None]:
    """Données des modules (chaque source peut manquer sans gêner les autres).
    besoin : modules réellement affichés (None = tous). alertes=True : calcul et historisation des alertes quoi qu'il arrive."""
    veut = (lambda cle: True) if besoin is None else (lambda cle: bool(SOURCES_MOD[cle] & besoin))
    plus = {}
    for cle, f, sql in (("ventes", get_ventes_jour, None), ("devis", get_devis, None), ("fraudes", get_fraudes, None), ("prix", get_prix, None), ("audit", get_audit, None), ("activite", get_activite, None), ("actifs", lambda: get_actifs(SQL_ACTIFS), ("actifs", SQL_ACTIFS)),
                        ("calendrier", lambda: get_calendrier(SQL_CALENDRIER, SQL_CALENDRIER_J), ("calendrier", SQL_CALENDRIER + "\n\n-- nombre de jours observés par jour de semaine\n" + SQL_CALENDRIER_J))):
        if not veut(cle):
            continue
        try:
            plus[cle] = chrono(cle, f)
            if sql:
                trace_sql(*sql)
        except Exception as ex:
            plus[cle] = None
            plus.setdefault("erreurs", {})[cle] = motif_sql(ex) if not isinstance(ex, RuntimeError) else str(ex)
    try:   # 15 · niveaux d'accès
        if not veut("niveaux"):
            raise LookupError
        ctl15, nu15 = chrono("niveau", lambda: get_niveaux(SQL_CTL, SQL_NIV_USERS))
        trace_sql("niveau", SQL_CTL + "\n\n" + SQL_NIV_USERS)
        nv = pd.to_numeric(nu15["Niveau"], errors="coerce").fillna(0).astype(int)
        cv = pd.to_numeric(ctl15["Niveau_voir"], errors="coerce").fillna(0)
        cm = pd.to_numeric(ctl15["Niveau_modifier"], errors="coerce").fillna(0)
        plus["niveaux"] = {"rep": {int(k): int(v) for k, v in nv.value_counts().sort_index().items()}, "n_users": len(nu15),
                           "n_ctl": len(ctl15), "n_rest": int(((cv > 0) | (cm > 0)).sum())}
    except Exception:
        plus["niveaux"] = None
    try:   # 18 à 23 · santé de la base de données
        if not veut("base"):
            raise LookupError
        plus["base"] = chrono("base", analyse_base)
        trace_sql("base", "\n\n".join(f"-- {k}\n{v}" for k, v in SQL_BASE.items()) + "\n\n-- blocages\n" + SQL_BLOCAGES)
    except Exception:
        plus["base"] = None
    try:   # 17 · historique des alertes (base locale)
        if not veut("histo"):
            raise LookupError
        plus["histo"] = chrono("histo", lambda: lire_historique_alertes(300))
    except Exception:
        plus["histo"] = None
    try:   # 16 · synthèse par utilisateur
        if not veut("niv_users"):
            raise LookupError
        plus["niv_users"] = chrono("niv_users", lambda: synthese_niv(st.session_state.get("niv_ge", True), st.session_state.get("niv_restr", True)))
    except Exception:
        plus["niv_users"] = None
    try:
        if not (alertes or veut("alertes")):
            raise LookupError
        etats = lire_etats_alertes(st.session_state.get("utilisateur", ""))
        tout_al = chrono("alertes", calcul_alertes)
        historiser_alertes(tout_al)          # aussi à chaque rafraîchissement automatique (fragments)
        plus["alertes"] = [a for a in tout_al if etats.get(a["id"]) != "resolue"]
        plus["alertes_suivi"] = [(a, etats.get(a["id"])) for a in tout_al]
        plus["etats_alertes"] = etats
    except Exception:
        plus["alertes"] = []
        plus["alertes_suivi"] = []
    try:
        if not veut("log"):
            raise LookupError
        log_h = chrono("log", get_log_heures)
        trace_sql("log", "-- connexions par heure\n" + SQL_LOG_H + "\n\n-- période couverte\n" + SQL_LOG_TOT)
    except Exception:
        log_h = None                           # SESSIONS_LOG absente ou non lisible : sessions ouvertes
    return plus, log_h


def get_users() -> pd.DataFrame:
    return query(f"SELECT TOP (:n) * FROM {U} ORDER BY NOM", n=MAX_ROWS)


def droit(row, prefix) -> str:
    if row.get(f"{prefix}_MOD"):
        return "Modification"
    if row.get(f"{prefix}_VISU"):
        return "Lecture"
    return "—"


def is_bool_col(s: pd.Series) -> bool:
    vals = set(s.dropna().unique())
    return s.dtype == bool or (len(vals) > 0 and vals <= {True, False, 0, 1})


# --------------------------------------------------------------------------- composants HTML

e = lambda v: html.escape("" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
MICRO = f"font-family:{FB};font-size:12px;font-weight:600;letter-spacing:.22em;color:{MU}"


def brackets() -> str:
    return ""   # équerres cuivre retirées : le liseré cuivre en haut du module les remplace
    s = "position:absolute;width:12px;height:12px;pointer-events:none;"
    return (f'<span aria-hidden="true" style="{s}top:-1px;left:-1px;border-top:2px solid {AC};border-left:2px solid {AC}"></span>'
            f'<span aria-hidden="true" style="{s}bottom:-1px;right:-1px;border-bottom:2px solid {AC};border-right:2px solid {AC}"></span>')


ANIM = {"on": False}   # True uniquement au premier affichage : l'apparition en cascade ne se rejoue pas à chaque rafraîchissement


def fx(delay: float, cls: str = "mc-fu") -> tuple[str, str]:
    """(attribut class, morceau de style) pour animer un élément avec un délai, si l'animation est active."""
    if not ANIM["on"]:
        return "", ""
    return f' class="{cls}"', f"animation-delay:{delay + ANIM.get('offset', 0):.2f}s;"


def chevrons(size: int, c1: str, c2: str, width: float = 9, op2: float = .7) -> str:
    """Logo SONDE réduit (3 chevrons) pour les titres, filigranes et états vides."""
    j = f'stroke-linejoin="miter" stroke-linecap="butt" stroke-miterlimit="10" fill="none" stroke-width="{width}"'
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 100 100" aria-hidden="true" style="flex:none;vertical-align:middle">'
            f'<polyline points="10,14 50,48 90,14" stroke="{c1}" {j}/>'
            f'<polyline points="22,36 50,60 78,36" stroke="{c1}" opacity="{op2}" {j}/>'
            f'<polyline points="34,58 50,72 66,58" stroke="{c2}" {j}/></svg>')


def watermark() -> str:
    """Grand logo SONDE en filigrane, en bas à droite des modules (pas de filigrane en thème Workspace)."""
    if THEME_UI == "WORKSPACE":
        return ""
    return (f'<span aria-hidden="true" style="position:absolute;right:-14px;bottom:-22px;z-index:-1;opacity:.07;pointer-events:none">'
            f'{chevrons(150, TX, TX, 7, 1)}</span>')


def empty(msg: str) -> str:
    return (f'<div style="display:flex;align-items:center;gap:12px;padding:14px 0">{chevrons(26, MU, AC)}'
            f'<span style="{MICRO}">{msg}</span></div>')


def panel(inner: str, extra: str = "", delay: float | None = None, alert: bool = False) -> str:
    cls, dl = fx(delay) if delay is not None else ("", "")
    strip = ((f'<span aria-hidden="true" style="position:absolute;left:-1px;right:-1px;top:-1px;height:4px;'
              f'background:{RED};border-radius:8px 8px 0 0"></span>') if THEME_UI == "WORKSPACE" else   # Workspace : liseré rouge uni, sans hachures
             (f'<span aria-hidden="true" style="position:absolute;left:0;right:0;top:0;height:10px;'
              f'background-image:{HATCH};opacity:.85"></span>')) if alert else ""
    return (f'<div{cls} style="position:relative;background:{SF};border:none;border-top:2px solid {AC};'
            f'padding:18px 22px;display:flex;flex-direction:column;gap:6px;min-width:0;isolation:isolate;overflow:hidden;{extra};{dl}">'
            f'{watermark()}{brackets()}{strip}{inner}</div>')


def head(num: str, label: str, right: str) -> str:
    return (f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding-bottom:10px;border-bottom:1px solid {LN}">'
            f'<h2 style="margin:0;font-family:{FH};font-size:14px;font-weight:700;letter-spacing:.14em;color:{TX}">'
            f'<span style="display:inline-flex;align-items:center;gap:8px">{chevrons(18, TX, AC, 11)}'
            f'<span style="color:{AC}">{num}</span> {label}</span></h2><span style="{MICRO}">{right}</span></div>')


def ring(frac: float, big: str, small: str, col: str, delay: float = 0) -> str:
    acls, adl = fx(delay, "mc-arc")
    r = 46
    c = 2 * math.pi * r
    frac = max(0.0, min(1.0, frac))
    return (f'<div style="position:relative;width:120px;height:120px;flex:none">'
            f'<svg width="120" height="120" viewBox="0 0 120 120" aria-hidden="true" style="position:absolute;inset:0">'
            f'<circle cx="60" cy="60" r="56" fill="none" stroke="{LN}" stroke-width="1" stroke-dasharray="2 4"/>'
            f'<circle cx="60" cy="60" r="{r}" fill="none" stroke="{LN}" stroke-width="6"/>'
            f'<circle{acls} cx="60" cy="60" r="{r}" fill="none" stroke="{col}" stroke-width="6" style="{adl}" '
            f'stroke-dasharray="{c * frac:.1f} {c:.1f}" transform="rotate(-90 60 60)"/></svg>'
            f'<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px">'
            f'<span style="font-family:{FH};font-size:28px;font-weight:700;line-height:1;color:{TX}">{e(big)}</span>'
            f'<span style="{MICRO};font-size:11px;letter-spacing:.12em">{e(small)}</span></div></div>')


def kpi(num: str, code: str, label: str, ring_html: str, note: str, alert: bool, delay: float = 0) -> str:
    return panel(
        f'<div class="sd-kpi" style="display:flex;align-items:center;gap:20px">{ring_html}'
        f'<div style="display:flex;flex-direction:column;gap:6px;min-width:0">'
        f'<span style="{MICRO}"><span style="color:{AC}">{num}</span></span>'
        f'<span style="font-family:{FH};font-size:15px;font-weight:700;letter-spacing:.06em;color:{TX}">{label}</span>'
        f'<span style="font-family:{FB};font-size:15px;color:{WA if alert else MU}">{e(note)}</span></div></div>',
        delay=delay, alert=alert)


def logo_sonde(size: int = 46) -> str:
    """Logo SONDE : trois chevrons empilés vers le bas (dérivés du triangle inversé)."""
    j = 'stroke-linejoin="miter" stroke-linecap="butt" stroke-miterlimit="10" fill="none" stroke-width="7"'
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 100 100" role="img" aria-label="Logo Sonde">'
            f'<polyline points="10,14 50,48 90,14" stroke="{HX}" {j}/>'
            f'<polyline points="22,36 50,60 78,36" stroke="{HX}" opacity=".7" {j}/>'
            f'<polyline points="34,58 50,72 66,58" stroke="{HA}" {j}/></svg>')


def logo_sonde_clair(size: int = 46) -> str:
    """Logo SONDE pour fond ardoise : chevrons clairs, dernier chevron cuivre."""
    j = 'stroke-linejoin="miter" stroke-linecap="butt" stroke-miterlimit="10" fill="none" stroke-width="7"'
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 100 100" role="img" aria-label="Logo Sonde">'
            f'<polyline points="10,14 50,48 90,14" stroke="{TX}" {j}/>'
            f'<polyline points="22,36 50,60 78,36" stroke="{TX}" opacity=".7" {j}/>'
            f'<polyline points="34,58 50,72 66,58" stroke="{AC}" {j}/></svg>')


def header(driver: str) -> str:
    """En-tête sur le bandeau ardoise : grand logo et nom SONDE by QITO alignés à gauche, opérateur et heure à droite."""
    SF, LN, TX, MU, AC, FH, FB = BSF, BLN, BTX, BMU, BAC, "'Michroma',sans-serif", "'Rajdhani',sans-serif"   # bandeau toujours ardoise
    c1, d1 = fx(.1)
    j = 'stroke-linejoin="miter" stroke-linecap="butt" stroke-miterlimit="10" fill="none" stroke-width="7"'
    logo = (f'<svg width="64" height="64" viewBox="0 0 100 100" role="img" aria-label="Logo Sonde" style="flex:none">'
            f'<polyline points="10,14 50,48 90,14" stroke="{TX}" {j}/><polyline points="22,36 50,60 78,36" stroke="{TX}" opacity=".7" {j}/>'
            f'<polyline points="34,58 50,72 66,58" stroke="{AC}" {j}/></svg>')
    # carte opérateur (proposition 1) : avatar à l'initiale, nom, rôle · heure, séparateur ; les deux boutons carrés se calent à droite
    nom = str(st.session_state.get("utilisateur", "") or "")
    try:
        role = "ADMINISTRATEUR" if (compte(nom) or {}).get("role") == "admin" else "UTILISATEUR"
    except Exception:
        role = "OPÉRATEUR"
    carte = (f'<div class="sd-op" style="margin-left:auto;display:flex;align-items:center;gap:12px">'
             f'<div aria-hidden="true" style="width:40px;height:40px;border-radius:50%;background:{AC};color:{SF};display:flex;align-items:center;justify-content:center;'
             f'font-family:{FH};font-size:18px;font-weight:700;flex:none">{e(nom[:1].upper() or "?")}</div>'
             f'<div style="line-height:1.25">'
             f'<div style="font-family:{FB};font-size:16px;font-weight:700;letter-spacing:.02em;color:{TX}">{e(nom[:1].upper() + nom[1:])}</div>'
             f'<div style="font-family:{FB};font-size:10px;font-weight:700;letter-spacing:.22em;color:{MU}">{role} · MAJ {datetime.now():%H:%M:%S}</div></div>'
             f'<div aria-hidden="true" style="width:1px;height:30px;background:{LN};margin-left:6px"></div></div>')
    return (
        f'<div class="sd-hdr">'
        f'<header{c1} style="display:flex;align-items:center;gap:18px;min-height:72px;{d1}">'
        f'{logo}'
        f'<div><h1 style="margin:0;padding:0;font-family:{FH};font-size:40px;font-weight:700;letter-spacing:.16em;color:{TX};line-height:1.05">'
        f'SONDE<span style="display:inline-flex;align-items:baseline;gap:6px;margin-left:0;vertical-align:baseline"><span style="font-family:{FB};font-size:16px;font-weight:600;letter-spacing:.08em;color:{MU}">by</span><img src="{QITO_CLAIR}" alt="QITO" style="height:22px;width:auto;position:relative;top:1.4px"></span></h1>'
        f'<p style="margin:4px 0 0;font-family:{FB};font-size:11px;font-weight:600;letter-spacing:.22em;color:{MU}">'
        f'{"VERSION DÉMO · DONNÉES FICTIVES" if DEMO else "CONTRÔLE DE LA BASE MERCATOR · LECTURE SEULE"}</p></div>'
        f'{carte}'
        f'</header></div>')


def statut_html(driver: str) -> str:
    """Ligne système affichée en bas de page, sous la bande « zone restreinte »."""
    return (f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;margin:14px 0 6px;font-family:{FB};font-size:11px;'
            f'font-weight:600;letter-spacing:.22em;color:{HM}">'
            f'<span>SYS.QITO // {e(SQL_CFG.get("base", "")).upper()} // <span style="color:{HA}">LIAISON ÉTABLIE</span></span>'
            f'<span>OPÉRATEUR <span style="color:{HA}">{e(st.session_state.get("utilisateur", "")).upper()}</span> // '
            f'MAJ {datetime.now():%H:%M:%S} // PILOTE {e(driver).upper()}</span></div>')


OEIL = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" fill="none" '
        'stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="currentColor"/></svg>')
OEIL_OFF = OEIL.replace("</svg>", '<path d="M3 3l18 18" stroke="currentColor" stroke-width="2.2"/></svg>')


def tdb_vide() -> str:
    """Tableau de bord jamais configuré (proposition 2) : un tableau de bord en couleurs, flouté et estompé en fond,
    pour deviner ce que ça pourrait donner sans lire aucune donnée ; une carte au centre explique quoi faire."""
    BL, VE, GR = "#4FA3E0", "#3FD08A", "#56636F"
    ws = THEME_UI == "WORKSPACE"     # carte blanche à filet gris et bouton cuivre arrondi (style Workspace)
    if ws:
        GR = "#DADCE0"
    barre = lambda w, c=GR: f'<div style="height:9px;border-radius:2px;width:{w}%;background:{c}"></div>'
    lignes = lambda ws: "".join(barre(w) for w in ws)
    anneau = lambda col, f: (f'<svg width="70" height="70" viewBox="0 0 64 64" style="flex:none"><circle cx="32" cy="32" r="26" fill="none" stroke="{'#E8EAED' if ws else '#3A4552'}" stroke-width="7"/>'
                             f'<circle cx="32" cy="32" r="26" fill="none" stroke="{col}" stroke-width="7" stroke-dasharray="{163 * f:.0f} 200" transform="rotate(-90 32 32)"/></svg>')
    hauts = [35, 60, 45, 80, 70, 30, 55, 90, 75, 40, 65, 50, 85, 60, 35, 70, 45, 25]
    barres = ('<div style="display:flex;align-items:flex-end;gap:5px;height:170px;margin-top:auto">'
              + "".join(f'<i style="flex:1;height:{h}%;background:{AC if h < 80 else WA}"></i>' for h in hauts) + '</div>')
    courbe = (f'<svg width="100%" height="80" viewBox="0 0 200 80" preserveAspectRatio="none" style="margin-top:auto">'
              f'<path d="M0 70 L30 55 L60 60 L90 30 L120 40 L150 15 L200 25 L200 80 L0 80Z" fill="{BL}" opacity=".3"/>'
              f'<path d="M0 70 L30 55 L60 60 L90 30 L120 40 L150 15 L200 25" fill="none" stroke="{BL}" stroke-width="3"/></svg>')
    kpi = lambda col, f: (f'<div style="display:flex;gap:14px;align-items:center">{anneau(col, f)}<div style="flex:1;display:flex;flex-direction:column;gap:8px">'
                          f'<div style="font-family:{FH};font-size:28px;color:{TX}">42</div>{barre(70)}</div></div>')
    liste = "".join(f'<div style="display:flex;gap:10px;align-items:center"><i style="width:10px;height:10px;background:{c}"></i>{barre(w)}</div>'
                    for c, w in ((WA, 80), (AC, 65), (AC, 75), (BL, 55), (VE, 70)))
    gm = lambda c, r, w, h, inner, col=AC: (f'<div style="grid-column:{c}/span {w};grid-row:{r}/span {h};background:{SF};'
                                            + (f'border:1px solid #DADCE0;border-radius:8px;' if ws else f'border-top:2px solid {col};box-shadow:0 6px 18px rgba(15,20,26,.25);')
                                            + f'padding:14px 16px;display:flex;flex-direction:column;gap:10px;overflow:hidden">{inner}</div>')
    fond = (gm(1, 1, 4, 3, kpi(AC, .7)) + gm(5, 1, 4, 3, kpi(BL, .45)) + gm(9, 1, 4, 3, kpi(VE, .85))
            + gm(1, 4, 8, 5, lignes([40]) + barres) + gm(9, 4, 4, 5, lignes([60]) + liste, WA)
            + gm(1, 9, 5, 3, lignes([50]) + courbe, BL) + gm(6, 9, 7, 3, lignes([85, 60, 75, 50])))
    return (f'<style>'
            f'.tv {{ position:relative; height:800px; }}'
            # pas de bloc de fond : des modules fantômes séparés, posés directement sur le quadrillage de la page, comme les vrais
            f'.tv-g {{ position:absolute; inset:0; display:grid; grid-template-columns:repeat(12,minmax(0,1fr)); grid-auto-rows:56px; gap:18px;'
            f'filter:blur(3.5px); opacity:.55; pointer-events:none; }}'
            + (f'.tv-c {{ position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); background:#FFFFFF; border:1px solid #DADCE0;'
               f'border-radius:8px; padding:28px 36px; text-align:center; min-width:min(480px,90%); box-shadow:0 1px 3px rgba(60,64,67,.3), 0 4px 12px rgba(60,64,67,.15); }}'
               f'.sd-goto-dispo {{ display:inline-flex; align-items:center; gap:8px; background:{AC}; color:#FFFFFF; border:0; cursor:pointer; border-radius:4px;'
               f'font-family:\'Roboto\',sans-serif; font-weight:500; letter-spacing:.03em; font-size:14px; padding:10px 22px; box-shadow:0 1px 3px rgba(60,64,67,.3); }}'
               f'.sd-goto-dispo:hover {{ background:#A85A22; }}' if ws else
               f'.tv-c {{ position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); background:rgba(20,26,33,.94); border:1px solid {AC};'
               f'padding:26px 34px; text-align:center; min-width:min(480px,90%); box-shadow:0 20px 50px rgba(0,0,0,.45); }}'
               f'.sd-goto-dispo {{ display:inline-flex; align-items:center; gap:8px; background:{AC}; color:#11161C; border:0; cursor:pointer;'
               f'font-family:{FB}; font-weight:700; letter-spacing:.12em; font-size:13px; padding:10px 20px; }}'
               f'.sd-goto-dispo:hover {{ filter:brightness(1.1); }}') +
            f'</style>'
            f'<div class="tv"><div class="tv-g" aria-hidden="true">{fond}</div>'
            f'<div class="tv-c"><div style="display:flex;justify-content:center;margin-bottom:12px">{chevrons(30, TX, AC)}</div>'
            f'<div style="font-family:{FH};font-size:17px;letter-spacing:.12em;color:{TX};margin-bottom:10px">VOTRE TABLEAU DE BORD</div>'
            f'<div style="font-family:{FB};font-size:16px;color:{MU};margin-bottom:18px">Il est vide pour l’instant. Choisissez vos modules :<br>'
            f'ils apparaîtront ici, à la place de cet aperçu.</div>'
            f'<button type="button" class="sd-goto-dispo">⠿ {"Passer en mode disposition" if ws else "PASSER EN MODE DISPOSITION"}</button></div></div>')


def overview_html(sess: pd.DataFrame, locks: pd.DataFrame, n_users: int, ordre: list | None = None, edit: bool = False,
                  masques: list | None = None, couleurs: dict | None = None, largeurs: dict | None = None,
                  hauteurs: dict | None = None, positions: dict | None = None, log_h: tuple | None = None,
                  plus: dict | None = None, vue: str = "tdb", seulement: list | None = None, cats: dict | None = None,
                  masques_tdb: list | None = None) -> str:
    n_sess, n_locks = len(sess), len(locks)
    n_orph = int(locks["Orphelin"].sum()) if n_locks else 0
    n_inact = int(sess["Inactif"].fillna(0).astype(bool).sum()) if n_sess else 0
    n_ghost = int(sess["Statut"].isin(["Fantôme (SPID absent)", "SPID réutilisé"]).sum()) if n_sess else 0

    mods = {}
    mods["k1"], mods["k2"], mods["k3"] = (
        kpi("01", "USERS", "PROFILS UTILISATEURS", ring(1, str(n_users), "PROFILS", A2, .55),
            f"{n_users} profils dans USERS", False, .3),
        kpi("02", "SESSIONS", "SESSIONS ACTIVES",
              ring(n_sess / n_users if n_users else 0, f"{n_sess}", f"/ {n_users}", AC, .67),
              f"{n_ghost} session(s) fantôme(s)" if n_ghost
              else f"{n_inact} inactive(s)" if n_inact else f"{n_sess} poste(s) connecté(s)", n_ghost > 0, .42),
        kpi("03", "DOCLOCK", "DOCUMENTS VERROUILLÉS",
              ring(n_orph / n_locks if n_locks else 0, f"{n_locks}", "VERROUS", WA, .79),
              f"{n_orph} verrou(s) orphelin(s)" if n_orph else "Aucun verrou orphelin", n_orph > 0, .54))

    th = f"{MICRO};font-size:11px"
    # utilisateurs connectés : pile de pastilles à initiales + liste compacte (couleur = état de la session)
    # Mercator ouvert sur son écran d'identification : la session existe mais aucun utilisateur n'est connecté
    anonyme = lambda r: str(r.Utilisateur or "").strip().upper() in ("", "NOT LOGGED IN", "NAN", "NONE")

    def etat_col(r) -> str:
        return WA if str(r.Statut).startswith(("Fant", "SPID")) else MU if r.Inactif else AC

    def initiales(nom) -> str:
        mots = [m for m in re.split(r"[\s._-]+", str(nom or "").strip()) if m]
        if not mots:
            return "?"
        return (mots[0][0] + (mots[1][0] if len(mots) > 1 else mots[0][1:2])).upper()

    veille = lambda r: bool(r.Inactif) and not str(r.Statut).startswith(("Fant", "SPID")) and not anonyme(r)

    def pastille(r, k: int, sz: int = 44) -> str:
        if anonyme(r):   # pastille vide en pointillés, cadenas au centre
            return (f'<span title="Non identifié · {e(r.Machine)}" style="position:relative;flex:none;margin-left:{0 if k == 0 else -12}px;z-index:{20 - k};border-radius:50%;background:{SF}">'
                    f'<span style="width:{sz}px;height:{sz}px;border-radius:50%;background:{SF};border:2px dashed {A2};box-shadow:0 0 0 3px {SF};'
                    f'display:flex;align-items:center;justify-content:center">'
                    f'<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="10" rx="1" fill="none" '
                    f'stroke="{A2}" stroke-width="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3" fill="none" stroke="{A2}" stroke-width="2"/></svg>'
                    f'</span></span>')
        col, zz = etat_col(r), veille(r)
        return (f'<span title="{e(r.Utilisateur)} · {e(r.Machine)}{" · EN VEILLE" if zz else ""}" style="position:relative;flex:none;'
                f'margin-left:{0 if k == 0 else -12}px;z-index:{20 - k};border-radius:50%;background:{SF}">'
                f'<span style="position:relative;width:{sz}px;height:{sz}px;border-radius:50%;background:{LN};border:2px solid {col};'
                f'box-shadow:0 0 0 3px {SF};display:flex;align-items:center;justify-content:center;{"opacity:.55;filter:grayscale(1);" if zz else ""}'
                f'font-family:{FH};font-size:{round(sz * .3)}px;font-weight:700;letter-spacing:.04em;color:{TX}">{e(initiales(r.Utilisateur))}'
                f'<span style="position:absolute;right:-1px;bottom:-1px;width:10px;height:10px;border-radius:50%;background:{col};'
                f'border:2px solid {SF}"></span></span>'
                + (f'<span aria-hidden="true" style="position:absolute;right:-6px;top:-9px;font-family:{FH};font-size:10px;'
                   f'letter-spacing:.04em;color:{MU}">z<sup style="font-size:8px">z</sup></span>' if zz else "")
                + '</span>')

    vis = list(sess.itertuples())
    pile = ('<div style="display:flex;align-items:center;padding:12px 0 6px">'
            + "".join(pastille(r, k) for k, r in enumerate(vis[:7]))
            + (f'<span style="margin-left:-12px;width:44px;height:44px;border-radius:50%;background:{SF};border:2px solid {LN};display:flex;'
               f'align-items:center;justify-content:center;font-family:{FH};font-size:12px;color:{MU};box-shadow:0 0 0 3px {SF}">+{len(vis) - 7}</span>'
               if len(vis) > 7 else "")
            + f'<span style="margin-left:16px;font-family:{FH};font-size:26px;letter-spacing:.08em;color:{TX}">{n_sess}</span>'
              f'<span style="margin-left:8px;{MICRO};font-size:11px">EN LIGNE'
              + (f' · {sum(veille(r) for r in vis)} EN VEILLE' if any(veille(r) for r in vis) else "")
              + (f' · {sum(anonyme(r) for r in vis)} NON IDENTIFIÉ{"S" if sum(anonyme(r) for r in vis) > 1 else ""}' if any(anonyme(r) for r in vis) else "") + '</span></div>')
    def icone_pc(machine) -> str:   # poste de travail : icône, le nom du PC s'affiche au survol
        nom = e(machine) or "Poste inconnu"
        return (f'<span class="sd-tip" data-tip="{nom}" aria-label="Poste {nom}" role="img" style="position:relative;flex:none;display:inline-flex;align-items:center;'
                f'justify-content:center;width:26px;height:22px;border:1px solid {LN};cursor:help">'
                f'<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="1" fill="none" '
                f'stroke="{MU}" stroke-width="2"/><path d="M9 20h6M12 16v4" stroke="{MU}" stroke-width="2" stroke-linecap="round"/></svg></span>')

    def ligne_s(i: int, r) -> str:
        return (
        f'<div{fx(1.0 + i * .06)[0]} style="display:flex;align-items:center;gap:10px;padding:7px 0;border-top:1px solid {LN};'
        f'font-family:{FB};font-size:15px;{fx(1.0 + i * .06)[1]}">'
        f'<span style="display:contents">'
        f'<span aria-hidden="true" style="flex:none;width:8px;height:8px;border-radius:50%;'
        f'{f"border:1.5px dashed {A2}" if anonyme(r) else f"background:{etat_col(r)}"}"></span>'
        + (f'<b style="font-weight:700;color:{A2};white-space:nowrap;font-style:italic">Non identifié</b>'
           f'<span style="flex:none;font-family:{FH};font-size:9px;letter-spacing:.14em;color:{A2};padding:2px 6px;border:1px dashed {A2}">ÉCRAN DE LOGIN</span>'
           f'{icone_pc(r.Machine)}'
           if anonyme(r) else
           f'<b style="font-weight:700;color:{TX};white-space:nowrap;{"opacity:.6;" if veille(r) else ""}">{e(r.Utilisateur)}</b>')
        + ("" if anonyme(r) else f'<span style="flex:none;font-family:{FH};font-size:9px;letter-spacing:.14em;color:{MU};padding:2px 6px;border:1px solid {LN}">EN VEILLE</span>'
           if veille(r) else
           f'{icone_pc(r.Machine)}')
        + f'<span style="margin-left:auto;white-space:nowrap;font-weight:700;color:{A2 if anonyme(r) else TX if veille(r) else etat_col(r)};{"opacity:.75;" if veille(r) else ""}">{e(r.Durée)}</span></span></div>')

    # liste séparée en groupes, comme la proposition « DEUX GROUPES » : actifs, inactifs, non identifiés (et fantômes)
    fantome = lambda r: str(r.Statut).startswith(("Fant", "SPID")) and not anonyme(r)
    groupes = [("ACTIFS", AC, [r for r in vis if not anonyme(r) and not veille(r) and not fantome(r)]),
               ("FANTÔMES", WA, [r for r in vis if fantome(r)]),
               ("INACTIFS", MU, [r for r in vis if veille(r)]),
               ("NON IDENTIFIÉS", A2, [r for r in vis if anonyme(r)])]
    srows, k = "", 0
    for nom_g, col_g, rs in groupes:
        if not rs:
            continue
        srows += (f'<div style="display:flex;align-items:center;gap:10px;margin:{12 if srows else 6}px 0 2px">'
                  f'<span style="font-family:{FH};font-size:10px;font-weight:700;letter-spacing:.2em;color:{col_g};white-space:nowrap">{nom_g} · {len(rs)}</span>'
                  f'<span style="flex:1;height:1px;background:{LN}"></span></div>')
        for r in rs:
            srows += ligne_s(k, r).replace(f"border-top:1px solid {LN};", "", 1) if r is rs[0] else ligne_s(k, r)
            k += 1
    if not n_sess:
        pile, srows = "", empty("AUCUNE SESSION OUVERTE")

    def lock_row(i: int, r) -> str:
        c, d = fx(1.1 + i * .06)
        badge = (f'<span style="font-family:{FH};font-size:11px;font-weight:700;letter-spacing:.1em;padding:6px 10px;white-space:nowrap;'
                 + (f'background:{WA};color:{SF}">ORPHELIN' if r.Orphelin else f'border:1px solid {LN};color:{TX}">{e(r.DureeSession) or "—"}')
                 + '</span>')
        qui = f'{e(r.Utilisateur) or "SESSION INCONNUE"}' + (f' · {e(r.Machine)}' if e(getattr(r, "Machine", "")) else "")
        dte = getattr(r, "Date_doc", None)
        if pd.notna(dte) and not r.Orphelin:     # date et heure du document (PIEDS_V / PIEDS_A) à la place de la durée
            hre = getattr(r, "Heure_doc", "") or ""
            badge = (f'<span style="display:flex;flex-direction:column;align-items:flex-end;gap:2px;padding:6px 10px;border:1px solid {LN};white-space:nowrap">'
                     f'<span style="font-family:{FH};font-size:12px;font-weight:700;letter-spacing:.08em;color:{TX}">{dte:%d/%m/%Y}</span>'
                     + (f'<span style="font-family:{FH};font-size:11px;letter-spacing:.1em;color:{AC}">{e(hre)}</span>' if hre else "")
                     + '</span>')
        sens = getattr(r, "Sens", "") or ""
        if sens:   # document relié à son journal (SEQUENC)
            ton = {"VENTE": AC, "ACHAT": A2}.get(sens, MU)
            nom_j = getattr(r, "Libelle_journal", "") or ""
            gauche = (f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">'
                      f'<span style="font-family:{FH};font-size:9px;font-weight:700;letter-spacing:.14em;padding:3px 7px;border:1px solid {ton};color:{ton}">{e(sens)}</span>'
                      f'<span style="font-family:{FH};font-size:12px;font-weight:700;letter-spacing:.12em;color:{TX}">{e(r.Nature)}</span></div>'
                      f'<span style="font-family:{FH};font-size:clamp(11px, 4.1cqi, 18px);letter-spacing:.06em;color:{TX};margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">N° {e(r.Numero) or "—"}</span>'
                      f'<span style="font-family:{FB};font-size:12px;font-weight:700;letter-spacing:.14em;color:{MU}">JOURNAL '
                      f'<span style="color:{ton}">{e(r.Journal)}</span>{(" · " + e(nom_j).upper()) if nom_j else ""}</span>')
        else:
            gauche = f'<span style="font-family:{FB};font-size:15px;font-weight:700;letter-spacing:.04em;color:{TX}">{e(r.Document)}</span>'
        return (f'<div{c} style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:11px 0;border-top:1px solid {LN};{d}">'
                f'<div style="display:flex;flex-direction:column;gap:3px;min-width:0;flex:1">{gauche}'
                f'<span style="font-family:{FB};font-size:13px;color:{MU}">{qui}</span></div>{badge}</div>')

    lrows = "".join(lock_row(i, r) for i, r in enumerate(locks.rename(columns={"Durée session": "DureeSession"}).head(10).itertuples()))
    if not n_locks:
        lrows = empty("AUCUN DOCUMENT VERROUILLÉ")

    # sessions ouvertes par heure de connexion (données réelles : heure de MOMENT)
    # connexions par heure : historique SESSIONS_LOG (moyenne par jour) ; à défaut, sessions ouvertes (SESSIONS)
    if log_h and log_h[0]:
        moy, info = log_h
        actives = [h for h, v in moy.items() if v >= .05]   # heures où l'on se connecte vraiment (≥ 0,1 par jour affiché)
        hours = list(range(min([7] + actives), max([19] + actives) + 1))
        vals = [round(moy.get(h, 0.0), 1) for h in hours]
        fmt = lambda v: f"{v:.1f}".replace(".", ",") if v else "0"
        d0, d1 = pd.to_datetime(info.get("debut")), pd.to_datetime(info.get("fin"))
        sous_titre = (f"MOYENNE PAR JOUR · {d0:%d/%m/%Y} → {d1:%d/%m/%Y}" if pd.notna(d0) and pd.notna(d1)
                      else "MOYENNE PAR JOUR")
    else:
        hours = list(range(7, 20))
        counts = sess["Connecte_depuis"].dropna().dt.hour.value_counts() if n_sess else pd.Series(dtype=int)
        vals = [int(counts.get(h, 0)) for h in hours]
        fmt = str
        sous_titre = "SESSIONS OUVERTES"
    mx = max(vals + [1])
    seg = 6
    cols = "".join(
        f'<div style="flex:1;display:flex;flex-direction:column;gap:3px;min-width:0">'
        + "".join(f'<span{fx(1.3 + k * .05, "mc-rise")[0]} style="display:block;height:12px;background:{AC if j < round(v / mx * seg) else LN};'
                  f'opacity:{1 if j < round(v / mx * seg) else .55};{fx(1.3 + k * .05, "mc-rise")[1]}"></span>' for j in reversed(range(seg)))
        + f'<span style="{MICRO};font-size:11px;letter-spacing:.1em;text-align:center;margin-top:6px">{h:02d}H</span>'
          f'<span style="font-family:{FB};font-size:12px;text-align:center;color:{TX}">{fmt(v)}</span></div>'
        for k, (h, v) in enumerate(zip(hours, vals)))

    mods["m04"] = panel(head("04", "UTILISATEURS CONNECTÉS", "") + pile
                        + f'<div class="sd-scroll">{srows}</div>', "", .75)
    mods["m05"] = panel(head("05", "DOCUMENTS OUVERTS", "") + f'<div class="sd-scroll" style="margin-top:6px">{lrows}</div>', "", .87,
                        alert=n_orph > 0)
    mods["m06"] = panel(head("06", "SESSIONS PAR HEURE DE CONNEXION", sous_titre)
                        + f'<div style="display:flex;gap:10px;align-items:flex-end;margin-top:8px">{cols}</div>', delay=1.0)

    # ---- 07 · ventes du jour (PIEDS_V × SEQUENC)
    plus = plus or {}
    vj = plus.get("ventes")
    cpt = {"FACTURES": 0, "LIVRAISONS": 0, "COMMANDES": 0, "DEVIS": 0}
    n_nc, derniere = 0, ""
    if vj is not None and len(vj):
        for r in vj.itertuples():
            t, n = int(r.type) if pd.notna(r.type) else -1, int(r.n)
            if t == 1 and r.credit:
                n_nc += n
            else:
                k = {1: "FACTURES", 2: "LIVRAISONS", 3: "COMMANDES", 4: "DEVIS"}.get(t)
                if k:
                    cpt[k] += n
        derniere = heure_doc(max(str(x or "") for x in vj["derniere"]))
    n_ventes = sum(cpt.values()) + n_nc
    txt_derniere = f'dernière à <b style="color:{TX}">{e(derniere)}</b>' if derniere else ""
    tuile = lambda lab, v: (f'<div style="padding:10px 12px;background:rgba(0,0,0,.18);border-left:3px solid {AC};min-width:0">'
                            f'<div style="font-family:{FH};font-size:26px;line-height:1.1;color:{TX}">{v}</div>'
                            f'<div style="{MICRO};font-size:10px;letter-spacing:.16em">{lab}</div></div>')
    mods["m07"] = panel(head("07", "VENTES DU JOUR", "")
        + (f'<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:8px">'
           + "".join(tuile(k, f"{v}") for k, v in cpt.items()) + '</div>'
           + f'<div style="display:flex;justify-content:space-between;gap:10px;margin-top:6px;font-family:{FB};font-size:14px;color:{MU}">'
             f'<span>dont <b style="color:{TX}">{n_nc}</b> note(s) de crédit</span>'
             f'<span>{txt_derniere}</span></div>'
           if vj is not None else empty("VENTES ILLISIBLES · " + e((plus.get("erreurs") or {}).get("ventes", "PIEDS_V OU SEQUENC")).upper())), "", .9)

    # ---- 08 · utilisateurs les plus actifs (SESSIONS_LOG × USERS)
    ua = plus.get("actifs")
    if ua is not None and len(ua):
        mx_c = max(int(ua["connexions"].max()), 1)
        lignes = "".join(
            f'<div style="display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr) auto;gap:10px;align-items:center;padding:6px 0;'
            f'border-top:1px solid {LN};font-family:{FB};font-size:14px">'
            f'<b style="color:{TX};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{e(r.Utilisateur)}</b>'
            f'<span style="height:8px;background:{LN}"><span style="display:block;height:100%;width:{int(r.connexions) / mx_c * 100:.0f}%;background:{AC}"></span></span>'
            f'<span style="white-space:nowrap;color:{MU}"><b style="color:{TX}">{int(r.connexions)}</b> · {int(r.minutes) // 60} h</span></div>'
            for r in ua.itertuples())
        corps8 = f'<div class="sd-scroll" style="margin-top:4px">{lignes}</div>'
    else:
        corps8 = empty("HISTORIQUE SESSIONS_LOG INDISPONIBLE")
    mods["m08"] = panel(head("08", "UTILISATEURS LES PLUS ACTIFS", "CONNEXIONS · HEURES") + corps8, "", .95)

    # ---- 09 · versions de Mercator en service (SESSIONS.VERSIONS)
    vers = sess["Version"].dropna().astype(str).map(
        lambda v: (re.search(r"Mercator\.exe\s*:\s*([\d.]+)", v) or re.search(r"([\d]+\.[\d.]+)", v) or [None, "?"])[1]) if n_sess else pd.Series(dtype=str)
    vc = vers.value_counts()
    n_vers = len(vc)
    if n_vers:
        mx_v = int(vc.max())
        corps9 = (f'<div style="display:flex;align-items:baseline;gap:10px;margin-top:6px">'
                  f'<span style="font-family:{FH};font-size:34px;line-height:1;color:{WA if n_vers > 1 else TX}">{n_vers}</span>'
                  f'<span style="{MICRO};font-size:11px">VERSION{"S" if n_vers > 1 else ""} EN SERVICE</span></div>'
                  + "".join(f'<div style="display:flex;align-items:center;gap:10px;font-family:{FB};font-size:14px;color:{TX}">'
                            f'<span style="width:96px;font-weight:700">{e(v)}</span><span style="flex:1;height:9px;background:{LN}">'
                            f'<span style="display:block;height:100%;width:{c / mx_v * 100:.0f}%;background:{AC}"></span></span>'
                            f'<b style="width:28px;text-align:right">{c}</b></div>' for v, c in vc.items())
                  + ("" if n_vers > 1 else      # plusieurs versions : les barres suffisent, pas d'encadré d'avertissement
                     f'<div style="font-family:{FB};font-size:14px;color:{MU}">Tous les postes connectés sont à jour.</div>'))
    else:
        corps9 = empty("AUCUN POSTE CONNECTÉ")
    mods["m09"] = panel(head("09", "VERSIONS DÉPLOYÉES", "") + corps9, "", 1.0, alert=n_vers > 1)

    # ---- 10 · calendrier des connexions (SESSIONS_LOG) : moyenne par jour, jour de semaine × heure
    cal = plus.get("calendrier")
    pic_cal = "—"
    if cal is not None and len(cal[0]):
        cg, cj = cal
        jours_obs = {int(r.jour): max(int(r.jours), 1) for r in cj.itertuples()}
        moy_c = {(int(r.jour), int(r.h)): r.n / jours_obs.get(int(r.jour), 1) for r in cg.itertuples()}
        hrs = [h for h in range(24) if any(moy_c.get((d, h), 0) >= .05 for d in range(7))] or list(range(7, 19))
        hrs = list(range(min(hrs), max(hrs) + 1))
        jrs = [d for d in range(7) if any(moy_c.get((d, h), 0) for h in hrs)] or list(range(5))
        mx_h = max(moy_c.values()) if moy_c else 1
        nomj = ["LU", "MA", "ME", "JE", "VE", "SA", "DI"]
        (dp, hp) = max(moy_c, key=moy_c.get) if moy_c else (0, 0)
        pic_cal = f"{nomj[dp]} {hp:02d}H"
        grille = (f'<div style="display:grid;grid-template-columns:28px repeat({len(hrs)},minmax(0,1fr));gap:3px;margin-top:8px">'
                  + '<span></span>' + "".join(f'<span style="{MICRO};font-size:10px;letter-spacing:0;text-align:center">{h:02d}</span>' for h in hrs))
        for d in jrs:
            grille += f'<span style="{MICRO};font-size:10px;letter-spacing:.08em;align-self:center">{nomj[d]}</span>'
            for h in hrs:
                v = moy_c.get((d, h), 0)
                grille += (f'<span title="{nomj[d]} {h:02d} h : {v:.1f} connexion(s) par jour" style="height:22px;border:1px solid {LN};'
                           f'background:rgba(224,138,74,{min(1, v / mx_h):.2f})"></span>')
        grille += '</div>'
        corps10 = grille + (f'<div style="font-family:{FB};font-size:14px;color:{MU};margin-top:6px">pic : <b style="color:{TX}">{pic_cal}</b> · '
                            f'{moy_c[(dp, hp)]:.1f} connexion(s) par jour</div>').replace(".", ",", 1) if moy_c else grille
    else:
        corps10 = empty("HISTORIQUE SESSIONS_LOG INDISPONIBLE")
    mods["m10"] = panel(head("10", "CALENDRIER DES CONNEXIONS", "MOYENNE PAR JOUR") + corps10, "", 1.05)

    # ---- 11 · derniers devis (PIEDS_V × SEQUENC, journaux de type 4)
    age_txt = lambda j: f"{j} J" if j < 60 else f"{j // 30} MOIS" if j < 730 else f"{j // 365} ANS"
    dv = plus.get("devis")
    n_devis = int(dv["total"].iloc[0]) if dv is not None and len(dv) else 0
    if dv is not None:
        lignes_d = "".join(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:7px 0;border-top:1px solid {LN};'
            f'font-family:{FB};font-size:14px">'
            f'<span style="display:flex;flex-direction:column;min-width:0"><b style="color:{TX};white-space:nowrap">Devis {e(r.piece)}</b>'
            f'<span style="color:{MU};font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{e(r.client) or "—"} · '
            f'{pd.to_datetime(r.date_doc):%d/%m/%Y}</span></span>'
            f'<b style="white-space:nowrap;color:{WA if int(r.age) > 30 else TX}">{age_txt(int(r.age))}</b></div>' for r in dv.itertuples())
        corps11 = (f'<div style="display:flex;align-items:baseline;gap:10px;margin-top:6px">'
                   f'<span style="font-family:{FH};font-size:34px;line-height:1;color:{AC}">{n_devis}</span>'
                   f'<span style="{MICRO};font-size:11px">DEVIS SUR 30 JOURS</span></div>'
                   + (f'<div class="sd-scroll">{lignes_d}</div>' if len(dv) else empty("AUCUN DEVIS")))
    else:
        corps11 = empty("DEVIS ILLISIBLES · " + e((plus.get("erreurs") or {}).get("devis", "PIEDS_V OU SEQUENC")).upper())
    mods["m11"] = panel(head("11", "DERNIERS DEVIS", "") + corps11, "", 1.1)

    # ---- 24 · paiements annulés (HISCAISS.ANNULATION) et 25 · annulations par utilisateur — onglet FRAUDES
    eur = lambda v: (f"{float(v):,.2f}".replace(",", " ").replace(".", ",") + " €") if pd.notna(v) else "—"
    fr = plus.get("fraudes")
    err_fr = e((plus.get("erreurs") or {}).get("fraudes", "HISCAISS")).upper()
    n_annul = n_suppr = 0
    if fr is not None:
        an = fr["annul"]
        n_annul = int(an["n_tickets"].iloc[0]) if len(an) else 0
        tickets = []                                   # un ticket = tous ses mouvements HISCAISS, dans l'ordre
        for (jn, pc), g in an.groupby(["journal", "piece"], sort=False):
            g = g.reset_index(drop=True)
            # Mercator contre-passe l'encaissement par une ligne cochée ANNULATION (montant opposé) puis inscrit le nouveau :
            # ancien = encaissé juste avant la première contre-passation ; nouveau = encaissé aujourd'hui (somme de tout)
            mt = g["montant"].fillna(0).astype(float)
            i_an = int(g.index[g["annule"] == 1][0]) if (g["annule"] == 1).any() else len(g)
            ancien = float(mt.iloc[:i_an].sum())
            nouveau = float(mt.sum())
            tickets.append((jn, pc, g, ancien, nouveau, int(g["ticket_absent"].iloc[0])))
        n_suppr = sum(1 for t in tickets if t[5])
        diff_tot = sum(t[4] - t[3] for t in tickets)

        def statut24(ancien: float, nouveau: float, absent: int) -> tuple[str, str]:
            if absent:
                return "TICKET SUPPRIMÉ", WA
            if abs(nouveau) < 0.005:
                return "PLUS RIEN ENCAISSÉ", WA
            if abs(nouveau - ancien) >= 0.005:
                return "MONTANT MODIFIÉ", "#E8B54A"
            return "PAIEMENT REFAIT", MU

        def mouvement(r) -> str:
            quand = f"{pd.to_datetime(r.date_p):%d/%m}" + (f" {e(str(r.heure)[:5])}" if r.heure else "")
            qui = " · ".join(x for x in (e(r.utilisateur or ""), e(r.machine or "")) if x)
            barre = ""
            return (f'<div style="display:flex;justify-content:space-between;gap:10px;padding:2px 0 2px 12px;border-left:2px solid '
                    f'{WA if int(r.annule) else LN};font-size:12px;color:{MU}">'
                    f'<span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{quand}{" · " + qui if qui else ""}'
                    f'{(" · " + e(r.mode_lib)) if r.mode_lib else (f" · mode {int(r.mode)}" if pd.notna(r.mode) else "")}</span>'
                    f'<span style="white-space:nowrap"><b style="{barre}color:{MU if int(r.annule) else TX}">{eur(r.montant)}</b>'
                    + (f' <span style="color:{WA};letter-spacing:.06em">ANNULATION</span>' if int(r.annule) else "") + '</span></div>')

        def carte24(t) -> str:
            jn, pc, g, ancien, nouveau, absent = t
            lab, col = statut24(ancien, nouveau, absent)
            d = nouveau - ancien
            ecart = f' <span style="color:{WA if d < 0 else MU}">({"+" if d > 0 else "−" if d < 0 else ""}{eur(abs(d))})</span>' if abs(d) >= 0.005 else ""
            return (f'<div style="padding:8px 0;border-top:1px solid {LN};font-family:{FB};font-size:14px">'
                    f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px">'
                    f'<b style="color:{TX};white-space:nowrap">{e(jn)} {e(pc)}</b>'
                    f'<b style="white-space:nowrap;font-size:12px;letter-spacing:.06em;color:{col}">{lab}</b></div>'
                    f'<div style="margin:2px 0 4px;color:{MU};font-size:13px">ancien <b style="color:{TX}">{eur(ancien)}</b>'
                    f' → nouveau <b style="color:{TX}">{eur(nouveau)}</b>{ecart} · {len(g)} mouvement(s)</div>'
                    + "".join(mouvement(r) for r in g.itertuples()) + '</div>')
        tuile24 = lambda lab, v, col: (f'<div style="padding:10px 12px;background:rgba(0,0,0,.18);border-left:3px solid {col};min-width:0">'
                                       f'<div style="font-family:{FH};font-size:24px;line-height:1.1;color:{TX};white-space:nowrap">{str(v).replace("€", f'<span style="font-family:{FB};font-weight:700">€</span>')}</div>'
                                       f'<div style="{MICRO};font-size:10px;letter-spacing:.16em">{lab}</div></div>')
        corps24 = (f'<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px">'
                   + tuile24("TICKETS TOUCHÉS", f"{n_annul}", AC)
                   + tuile24("ÉCART NOUVEAU − ANCIEN", ("+" if diff_tot > 0 else "−" if diff_tot < 0 else "") + eur(abs(diff_tot)),
                             WA if diff_tot < -0.005 else AC)
                   + tuile24("TICKETS SUPPRIMÉS", f"{n_suppr}", WA if n_suppr else AC) + '</div>'
                   + (f'<div class="sd-scroll" style="margin-top:6px">{"".join(carte24(t) for t in tickets)}</div>'
                      if tickets else empty("AUCUN PAIEMENT ANNULÉ SUR 30 JOURS")))
    else:
        corps24 = empty("ENCAISSEMENTS ILLISIBLES · " + err_fr)
    mods["m24"] = panel(head("24", "PAIEMENTS ANNULÉS", "30 JOURS") + corps24, "", 1.1, alert=n_suppr > 0)

    if fr is not None:
        us = fr["users"]
        if len(us):
            tx = (us["annulations"] / us["paiements"].where(us["paiements"] > 0)).fillna(0)
            moy = float(us["annulations"].sum()) / max(1.0, float(us["paiements"].sum()))
            mx = max(1, int(us["annulations"].max()))
            lignes25 = ""
            for r, t in zip(us.itertuples(), tx):
                haut = t > max(2 * moy, 0.02) and int(r.annulations) >= 3   # nettement au-dessus de la moyenne
                col = WA if haut else AC
                lignes25 += (f'<div style="padding:7px 0;border-top:1px solid {LN};font-family:{FB};font-size:14px">'
                             f'<div style="display:flex;justify-content:space-between;gap:10px">'
                             f'<b style="color:{TX};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{e(r.utilisateur or "?")}</b>'
                             f'<span style="white-space:nowrap;color:{MU}"><b style="color:{col}">{int(r.annulations)}</b> / {int(r.paiements)}'
                             f' · {t * 100:.1f} %</span></div>'
                             f'<div style="display:flex;align-items:center;gap:8px;margin-top:4px">'
                             f'<span style="flex:1;height:4px;background:rgba(255,255,255,.08)"><span style="display:block;height:4px;'
                             f'width:{int(r.annulations) / mx * 100:.0f}%;background:{col}"></span></span>'
                             f'<span style="font-size:12px;color:{MU};white-space:nowrap">{eur(r.montant)}</span></div></div>')
            corps25 = (f'<div style="{MICRO};font-size:10px;margin-top:6px">ANNULATIONS / PAIEMENTS · MOYENNE {moy * 100:.1f} %</div>'
                       f'<div class="sd-scroll">{lignes25}</div>')
        else:
            corps25 = empty("AUCUNE ANNULATION SUR 30 JOURS")
    else:
        corps25 = empty("ENCAISSEMENTS ILLISIBLES · " + err_fr)
    mods["m25"] = panel(head("25", "ANNULATIONS PAR UTILISATEUR", "30 JOURS") + corps25, "", 1.15)

    # ---- 26 · prix anormaux — onglet FRAUDES
    px = plus.get("prix")
    err_px = e((plus.get("erreurs") or {}).get("prix", "LIGNES_V OU STOCK")).upper()
    n_art = n_pra = n_force = 0
    tuile_f = lambda lab, v, col: (f'<div style="padding:10px 12px;background:rgba(0,0,0,.18);border-left:3px solid {col};min-width:0">'
                                   f'<div style="font-family:{FH};font-size:24px;line-height:1.1;color:{TX};white-space:nowrap">{str(v).replace("€", f'<span style="font-family:{FB};font-weight:700">€</span>')}</div>'
                                   f'<div style="{MICRO};font-size:10px;letter-spacing:.16em">{lab}</div></div>')
    if px is not None:
        lp = px["lignes"]
        if len(lp):
            n_art, n_pra, n_force = int(lp["n_art"].iloc[0] or 0), int(lp["n_pra"].iloc[0] or 0), int(lp["n_force"].iloc[0] or 0)
            perte = float(lp["perte"].iloc[0] or 0)
        else:
            perte = 0.0

        def ligne26(r) -> str:
            if int(r.sous_pra):
                lab, col, ref = "SOUS LE PRIX D’ACHAT", WA, f"achat {eur(r.pra)}"
            elif int(r.sous_art):
                ecart = (1 - float(r.pu) / float(r.prix_art)) * 100 if r.prix_art else 0
                lab, col, ref = f"−{ecart:.0f} % SUR LE PRIX", "#E8B54A", f"article {eur(r.prix_art)}"
            else:
                lab, col, ref = "PRIX FORCÉ", MU, (f"article {eur(r.prix_art)}" if pd.notna(r.prix_art) else "")
            art = " · ".join(x for x in (e(r.article or ""), e((r.designation or "")[:40])) if x)
            net = f"{eur(r.pu_net)}" + (f" (remise {float(r.remise):.0f} %)" if float(r.remise or 0) else "")
            return (f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:7px 0;border-top:1px solid {LN};'
                    f'font-family:{FB};font-size:14px">'
                    f'<span style="display:flex;flex-direction:column;min-width:0">'
                    f'<b style="color:{TX};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{art}</b>'
                    f'<span style="color:{MU};font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
                    f'{e(r.journal)} {e(r.piece)} · {pd.to_datetime(r.date_p):%d/%m} · {e(r.utilisateur or "?")} · vendu {net}'
                    f'{" · " + ref if ref else ""}</span></span>'
                    f'<b style="white-space:nowrap;font-size:12px;letter-spacing:.06em;color:{col}">{lab}</b></div>')
        corps26 = (f'<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:8px">'
                   + tuile_f("SOUS PRIX D’ACHAT", f"{n_pra}", WA if n_pra else AC) + tuile_f("PRIX BAISSÉS", f"{n_art}", AC)
                   + tuile_f("PRIX FORCÉS", f"{n_force}", AC) + tuile_f("PERTE SOUS ACHAT", eur(perte), WA if perte > 0 else AC) + '</div>'
                   + (f'<div class="sd-scroll" style="margin-top:6px">{"".join(ligne26(r) for r in lp.itertuples())}</div>'
                      if len(lp) else empty("AUCUN PRIX ANORMAL SUR 30 JOURS")))
    else:
        corps26 = empty("PRIX ILLISIBLES · " + err_px)
    mods["m26"] = panel(head("26", "PRIX ANORMAUX", "30 JOURS") + corps26, "", 1.2, alert=n_pra > 0)

    # ---- 29 · AUDITING : bandeau de compteurs (proposition 4) puis tables modifiées + détail (panneau fusionné)
    # source : table AUDITING de Mercator (un enregistrement par champ modifié, avec ancienne et nouvelle valeur)
    au = plus.get("audit")
    err_au = e((plus.get("erreurs") or {}).get("audit", "TABLE AUDITING")).upper()
    PAL_T = [AC, "#4FA3E0", "#3FD08A", "#E8B54A", "#B48AE0", "#5FC9C0", "#E07AA0", "#9FB86A"]
    n_inhab = n_tot = n_tabs = 0
    lib_per = ""
    if au is not None:
        ag, dt, libs, jours_au = au["agr"], au["det"], au["libs"], au["jours"]
        auj = pd.Timestamp.now().normalize()
        lib_per = "AUJOURD’HUI" if jours_au == 1 else f"{jours_au} DERNIERS JOURS"
        jr = ag[ag["genre"] == "j"].copy()
        jr["d"] = pd.to_datetime(jr["k"], errors="coerce")
        par_jour = [int(jr.loc[jr["d"] == auj - pd.Timedelta(days=i), "n"].sum()) for i in range(jours_au - 1, -1, -1)] if jours_au > 1 else \
                   [int(jr.loc[jr["d"] == auj - pd.Timedelta(days=i), "n"].sum()) for i in range(1, -1, -1)]
        n_prec = int(jr.loc[jr["d"] < auj - pd.Timedelta(days=jours_au - 1), "n"].sum())
        hr = ag[ag["genre"] == "h"].copy()
        hr["k"] = pd.to_numeric(hr["k"], errors="coerce")
        par_heure = [int(hr.loc[hr["k"] == h, "n"].sum()) for h in range(24)]
        tb = ag[ag["genre"] == "t"].sort_values("n", ascending=False)
        tabs_au = [(str(r.k), int(r.n), str(r.x or "")) for r in tb.itertuples() if int(r.n) > 0]   # seulement les tables modifiées
        coul = {t: PAL_T[i % len(PAL_T)] for i, (t, _, _) in enumerate(tabs_au)}
        n_tot = sum(n for _, n, _ in tabs_au)
        n_tabs = len(tabs_au)
        us_ = ag[(ag["genre"] == "u") & (ag["k"] != "?")].set_index("k")["n"].sort_values(ascending=False)
        n_inhab = sum(par_heure[h] for h in range(24) if h < 7 or h >= 19)

        def courbe(vals, col, w=250, h=30):
            mx = max(vals + [1]); n = len(vals)
            pts = [(i * w / max(1, n - 1), h - 4 - v / mx * (h - 10)) for i, v in enumerate(vals)]
            d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
            return (f'<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" style="display:block;overflow:visible">'
                    f'<path d="{d} L{w} {h} L0 {h} Z" fill="{col}" opacity=".18"/>'
                    f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>')

        def pile(parts, w=250, h=10):
            tot = sum(v for _, v, _ in parts) or 1; x = 0; r = ""
            for nm, v, c in parts:
                ww = v / tot * w
                if ww > 0:
                    r += f'<rect x="{x:.1f}" y="0" width="{max(ww - 1.5, 0.5):.1f}" height="{h}" fill="{c}"><title>{e(nm)} : {v}</title></rect>'
                x += ww
            leg = "".join(f'<span style="display:inline-flex;align-items:center;gap:4px;margin-right:8px"><i style="width:8px;height:8px;background:{c};display:inline-block"></i>{e(nm)}</span>'
                          for nm, v, c in parts if v)
            return (f'<div style="width:100%"><svg width="100%" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" style="display:block">{r}</svg>'
                    f'<div style="margin-top:3px;font-size:10px;color:{MU};line-height:1.3;white-space:nowrap;overflow:hidden">{leg}</div></div>')

        def pastilles(noms):
            cols = [AC, "#4FA3E0", "#3FD08A", "#E8B54A", "#B48AE0", "#5FC9C0"]
            return ('<div style="display:flex;flex:none">' + "".join(
                f'<span title="{e(n)}" style="width:26px;height:26px;border-radius:50%;background:{cols[i % len(cols)]};border:2px solid {SF};'
                f'margin-left:{0 if i == 0 else -7}px;display:flex;align-items:center;justify-content:center;font-family:{FB};font-weight:700;'
                f'font-size:11px;color:{SF}">{e(n[:1].upper())}</span>' for i, n in enumerate(noms[:5]))
                + (f'<span style="width:26px;height:26px;border-radius:50%;background:{LN};border:2px solid {SF};margin-left:-7px;display:flex;'
                   f'align-items:center;justify-content:center;font-size:13px;color:{TX};font-weight:700">+{len(noms) - 5}</span>' if len(noms) > 5 else "")
                + '</div>')

        def barres_h(vals, w=250, h=30):
            hs = list(range(6, 22)); mx = max([vals[x] for x in hs] + [1]); bw = w / len(hs) - 2
            r = "".join(f'<rect x="{i * (bw + 2):.1f}" y="{h - vals[x] / mx * h:.1f}" width="{bw:.1f}" height="{max(vals[x] / mx * h, 1):.1f}" '
                        f'fill="{WA if (x < 7 or x >= 19) else LN}"><title>{x} h : {vals[x]}</title></rect>' for i, x in enumerate(hs))
            lab = ""
            return f'<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" style="display:block">{r}{lab}</svg>'

        def anneau(frac: float, col: str, txt: str, taille: int = 70) -> str:
            r = 26; c = 2 * math.pi * r; frac = max(0.0, min(1.0, frac))
            return (f'<svg width="{taille}" height="{taille}" viewBox="0 0 64 64" style="flex:none"><circle cx="32" cy="32" r="{r}" fill="none" stroke="{LN}" stroke-width="7"/>'
                    f'<circle cx="32" cy="32" r="{r}" fill="none" stroke="{col}" stroke-width="7" stroke-dasharray="{c * frac:.1f} {c:.1f}" transform="rotate(-90 32 32)"/>'
                    f'<text x="32" y="37" text-anchor="middle" font-family="Rajdhani,sans-serif" font-weight="700" font-size="14" fill="{TX}">{e(txt)}</text></svg>')

        def kpi_a(v, lab, sous, g, frac=None, txt=None, alerte=False):
            # proposition 2, version compacte : libellé, chiffre + info orange sur une ligne, petit graphique en dessous
            col = WA if alerte else AC
            return (f'<div style="display:flex;flex-direction:column;background:rgba(0,0,0,.18);border-left:3px solid {col};padding:8px 14px;min-width:0;overflow:hidden">'
                    f'<div style="{MICRO};font-size:10px">{lab}</div>'
                    f'<div style="display:flex;align-items:baseline;gap:10px;min-width:0;margin-top:2px">'
                    f'<span style="font-family:{FH};font-size:26px;line-height:1.1;color:{TX}">{v}</span>'
                    f'<span style="font-family:{FB};font-size:14px;font-weight:700;color:{col};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{sous}</span></div>'
                    f'<div style="margin-top:6px;display:flex;align-items:flex-end;min-height:30px">{g}</div></div>')
        evol = (f"{'▲ +' if n_tot >= n_prec else '▼ −'}{abs(n_tot - n_prec) * 100 // max(1, n_prec)} % vs période préc." if n_prec
                else "aucune modification avant")
        tete, n_tete = (tabs_au[0][0], tabs_au[0][1]) if tabs_au else ("", 0)
        corps_k = (f'<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:8px">'
                   # anneaux : période / période précédente, part de la 1re table, utilisateurs / profils, part d'inhabituel
                   + kpi_a(f"{n_tot}", "MODIFICATIONS", evol, courbe(par_jour, AC), n_tot / max(1, n_prec) / 2,
                           f"{n_tot * 100 // max(1, n_prec)} %" if n_prec else "—")
                   + kpi_a(f"{n_tabs}", "TABLES", f"{e(tete)} en tête" if tete else "aucune modification",
                           pile([(t, n, coul[t]) for t, n, _ in tabs_au]), n_tete / max(1, n_tot), f"{n_tete * 100 // max(1, n_tot)} %")
                   + kpi_a(f"{len(us_)}", "UTILISATEURS", (f"{e(us_.index[0])} : {int(us_.iloc[0])}" if len(us_) else "—"), pastilles(list(us_.index)),
                           len(us_) / max(1, n_users), f"{len(us_)}/{n_users}")
                   + kpi_a(f"{n_inhab}", "INHABITUELLES", "avant 7 h ou après 19 h", barres_h(par_heure),
                           n_inhab / max(1, n_tot), f"{n_inhab * 100 // max(1, n_tot)} %", alerte=n_inhab > 0)
                   + '</div>')

        def val_aud(v) -> str:
            t = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()
            if not t or t.startswith("1900-01-01"):
                return f'<i style="color:{MU}">vide</i>'
            m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):(\d{2}):\d{2}(?:\.\d+)?)?$", t)
            if m:
                y, mo, d, hh, mi = m.groups()
                t = f"{d}/{mo}/{y}" + (f" {hh}:{mi}" if hh and (hh, mi) != ("00", "00") else "")
            return e(t if len(t) <= 60 else t[:57] + "…")
        ACT = {"UPDATE": ("MODIFICATION", "#E8B54A"), "INSERT": ("CRÉATION", "#3FD08A"), "DELETE": ("SUPPRESSION", WA)}
        droites = ""
        for t, n_t, _ in tabs_au:
            d_t = dt[dt["t"] == t].copy()
            d_t["sec"] = pd.to_datetime(d_t["quand"]).dt.floor("s")
            # un événement = même enregistrement, même utilisateur, même action, même seconde : tous ses champs ensemble
            evts = []
            for (rid, sec, usr, act), g in d_t.groupby(["rowid", "sec", "utilisateur", "action"], sort=False, dropna=False):
                evts.append((sec, rid, usr, act, g))
            evts.sort(key=lambda x: x[0], reverse=True)
            lignes = ""
            for sec, rid, usr, act, g in evts[:80]:
                lab_a, col_a = ACT.get(str(act), (str(act or "?"), MU))
                lib = libs.get((t, str(rid)), "")
                champs = "".join(f'<div><span style="color:{MU}">{e(str(r.champ))}</span> : {val_aud(r.avant)} '
                                 f'<b style="color:{AC}">→</b> <b>{val_aud(r.apres)}</b></div>' for r in g.itertuples())
                lignes += (f'<tr><td>{sec:%H:%M:%S}' + (f'<div style="color:{MU};font-size:12px">{sec:%d/%m}</div>' if jours_au > 1 else "") + '</td>'
                           f'<td><b>{e(lib) if lib else e(str(rid))}</b>' + (f'<div style="color:{MU};font-size:12px">{e(str(rid))}</div>' if lib else "") + '</td>'
                           f'<td>{e(str(usr or "—"))}</td>'
                           f'<td><span class="aud-tag" style="color:{col_a};border-color:{col_a}">{lab_a}</span></td>'
                           f'<td style="white-space:normal">{champs}</td></tr>')
            reste = n_t - len(d_t)
            droites += (f'<div class="aud-d{" on" if t == tabs_au[0][0] else ""}" data-aud-t="{e(t)}">'
                        f'<div class="aud-dh"><span style="font-family:{FH};font-size:13px;letter-spacing:.12em;color:{TX}">'
                        f'<span style="display:inline-block;width:11px;height:11px;background:{coul[t]};margin-right:8px"></span>{e(t)}</span>'
                        f'<span style="{MICRO}">{n_t} CHAMP(S) MODIFIÉ(S) · {lib_per}</span></div>'
                        f'<div class="sd-scroll"><table class="aud-tb"><tr><th>HEURE</th><th>ÉLÉMENT</th><th>QUI</th><th>ACTION</th><th>MODIFICATION</th></tr>{lignes}</table>'
                        + (f'<div style="{MICRO};padding:8px 0">+ {reste} CHAMP(S) PLUS ANCIENS</div>' if reste > 0 else "") + '</div></div>')
        fmt_der = (lambda x: pd.to_datetime(x).strftime("%H:%M" if jours_au == 1 else "%d/%m %H:%M") if x else "—")
        gauche = "".join(
            f'<div class="aud-t{" on" if i == 0 else ""}" data-aud-t="{e(t)}" style="--c:{coul[t]}">'
            f'<span><b>{e(t)}</b></span><b style="color:{coul[t]}">{n_t}</b><span style="color:{MU}">{fmt_der(x)}</span></div>'
            for i, (t, n_t, x) in enumerate(tabs_au))
        corps29 = corps_k + (
            f'<div class="aud" style="margin-top:12px"><div class="aud-g"><div class="aud-gh"><span style="{MICRO}">TABLE</span><span style="{MICRO}">MODIF.</span>'
            f'<span style="{MICRO}">DERNIÈRE</span></div>{gauche}</div><div class="aud-r">{droites}</div></div>' if tabs_au else "")
    else:
        corps29 = empty("AUDITING ILLISIBLE · " + err_au)
    mods["m29"] = panel(head("29", "TABLES MODIFIÉES", lib_per) + corps29, "", 1.25, alert=n_inhab > 0)


    # ---- 12 · activité en direct : frise du jour + curseur « maintenant » (pièces, connexions, verrous orphelins)
    act = plus.get("activite")
    evs = []                                   # (minutes depuis minuit, genre, libellé court, détail)
    if act is not None:
        for r in act.itertuples():
            hh = heure_doc(r.heure)
            if not re.match(r"^\d{2}:\d{2}$", hh or ""):
                continue
            mn = int(hh[:2]) * 60 + int(hh[3:])
            if r.genre == "pi":
                nat = {1: "Facture", 2: "Livraison", 3: "Commande", 4: "Devis"}.get(int(r.type) if pd.notna(r.type) else -1, "Pièce")
                evs.append((mn, "pi", f"{hh} · {nat}", f"{nat} {'d’achat ' if r.sens == 'A' else ''}{r.piece}" + (f" · {r.qui}" if r.qui else "")))
            else:
                evs.append((mn, r.genre, f"{hh} · {str(r.qui or '').split(' ')[0].title()}",
                            f"{r.qui or ''} {'connecté' if r.genre == 'co' else 'déconnecté'}"))
    # sessions ouvertes aujourd'hui (table SESSIONS), si l'historique ne les a pas déjà
    if n_sess:
        auj = datetime.now().date()
        for r in sess.itertuples():
            if pd.notna(r.Connecte_depuis) and r.Connecte_depuis.date() == auj:
                mn = r.Connecte_depuis.hour * 60 + r.Connecte_depuis.minute
                if not any(g == "co" and abs(m - mn) <= 1 for m, g, *_ in evs):
                    nom = str(r.Utilisateur or "").strip()
                    evs.append((mn, "co", f"{r.Connecte_depuis:%H:%M} · {(nom.split(' ')[0].title() if nom and nom.upper() != 'NOT LOGGED IN' else 'Poste')}",
                                f"{nom if nom and nom.upper() != 'NOT LOGGED IN' else 'Poste non identifié'} · {r.Machine}"))
    maint = datetime.now().hour * 60 + datetime.now().minute
    if n_orph:
        evs.append((maint, "al", f"{n_orph} orphelin{'s' if n_orph > 1 else ''}", f"{n_orph} verrou(s) sans session"))
    evs.sort()
    deb = min([7 * 60] + [m for m, *_ in evs]) // 60 * 60
    fin = max([19 * 60, maint + 30] + [m for m, *_ in evs])
    fin = min(24 * 60, (fin + 59) // 60 * 60)
    pos = lambda m: (m - deb) / max(fin - deb, 1) * 100
    COL_EV = {"co": A2, "de": MU, "pi": AC, "al": WA}
    ICO_EV = {"co": '<path d="M4 12h12M12 7l5 5-5 5" stroke="currentColor" stroke-width="2.6" fill="none"/>',
              "de": '<path d="M20 12H8M12 7l-5 5 5 5" stroke="currentColor" stroke-width="2.6" fill="none"/>',
              "pi": '<path d="M6 3h9l4 4v14H6z" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M9 12h7M9 16h7" stroke="currentColor" stroke-width="2.2"/>',
              "al": '<path d="M12 3l10 18H2z" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M12 10v5M12 17v1" stroke="currentColor" stroke-width="2.4"/>'}
    # fil d'actualité : le plus récent en haut ; un événement de moins de 2 minutes glisse en place (animation .sd-neuf)
    LIB_EV = {"co": "CONNEXION", "de": "DÉCONNEXION", "pi": "PIÈCE", "al": "ALERTE"}
    fil = "".join(
        f'<div class="{"sd-neuf" if n == 0 and 0 <= maint - m <= 2 else ""}" style="position:relative;display:flex;gap:12px;align-items:flex-start;padding:8px 0">'
        f'<span style="position:relative;z-index:1;flex:none;width:24px;height:24px;border-radius:50%;background:{SF};border:2px solid {COL_EV[g]};'
        f'display:flex;align-items:center;justify-content:center;color:{COL_EV[g]}">'
        f'<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true">{ICO_EV[g]}</svg></span>'
        f'<span style="display:flex;flex-direction:column;gap:2px;min-width:0;flex:1">'
        f'<span style="display:flex;justify-content:space-between;gap:8px;align-items:baseline">'
        f'<b style="font-family:{FB};font-size:15px;color:{TX};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{e(det)}</b>'
        f'<span style="flex:none;font-family:{FH};font-size:11px;letter-spacing:.06em;color:{COL_EV[g]}">{m // 60:02d}:{m % 60:02d}</span></span>'
        f'<span style="{MICRO};font-size:10px;letter-spacing:.16em">{LIB_EV[g]}</span></span></div>'
        for n, (m, g, lab, det) in enumerate(reversed(evs)))
    frise = (f'<div class="sd-scroll" style="position:relative;margin-top:4px">'
             f'<span aria-hidden="true" style="position:absolute;left:12px;top:14px;bottom:14px;width:1px;background:{LN}"></span>{fil}</div>')
    n_ev = len([x for x in evs if x[1] != "al"])
    mods["m12"] = panel(head("12", "ACTIVITÉ EN DIRECT", f"AUJOURD’HUI · {n_ev}")
                        + (frise if evs else empty("AUCUN ÉVÉNEMENT AUJOURD’HUI POUR L’INSTANT")), "", 1.15)

    # 13 · alertes en cours (proposition 01) : trois compteurs par gravité, puis l'alerte la plus grave
    als = plus.get("alertes") or []
    n_al = len(als)
    cpt = {k: sum(1 for a in als if a["niv"] == k) for k in ("crit", "warn", "info")}
    n_crit = cpt["crit"]
    lien = (f'<span class="sd-goto-alertes" role="link" tabindex="0" style="cursor:pointer;{MICRO};font-size:9px;color:{AC}">'
            f'ONGLET ALERTES →</span>')
    if n_al:
        tuiles = "".join(
            f'<div style="flex:1;min-width:0;background:rgba(255,255,255,.04);border-top:3px solid {NIV_ALERTE[k][1]};padding:8px 10px">'
            f'<span style="{MICRO};font-size:9px;color:{NIV_ALERTE[k][1]}">{ {"crit": "CRITIQUES", "warn": "ATTENTION", "info": "INFO"}[k]}</span>'
            f'<div style="font-family:{FH};font-size:30px;color:{TX};line-height:1.15">{cpt[k]}</div></div>' for k in ("crit", "warn", "info"))
        a0 = als[0]
        lib0, col0 = NIV_ALERTE[a0["niv"]]
        corps13 = (f'<div style="display:flex;gap:8px;margin-top:10px">{tuiles}</div>'
                   f'<div style="margin-top:10px;border-left:3px solid {col0};padding:7px 10px;background:rgba(255,255,255,.04)">'
                   f'<span style="{MICRO};font-size:9px;color:{col0}">LA PLUS GRAVE · {lib0}</span>'
                   f'<div style="font-family:{FB};font-size:15px;font-weight:700;color:{TX}">{e(a0["titre"])}</div>'
                   f'<div style="font-family:{FB};font-size:13px;color:{MU}">{e(a0["detail"])}</div></div>')
    else:
        corps13 = (f'<div style="margin-top:10px;border-left:3px solid #3FD08A;padding:10px 12px;background:rgba(255,255,255,.04);'
                   f'font-family:{FB};font-size:15px;font-weight:700;color:{TX}">Aucune alerte en ce moment</div>')
    mods["m13"] = panel(head("13", "ALERTES EN COURS", lien) + corps13, "", 1.2)

    # ---- 30 · alertes par catégorie : une barre par domaine, découpée par gravité (alertes en cours, non résolues)
    CAT_LIB = {"BASE": "BASE DE DONNÉES", "DOCUMENTS": "DOCUMENTS", "FRAUDES": "FRAUDES", "SESSIONS": "SESSIONS", "UTILISATEURS": "UTILISATEURS"}
    par_cat = {c: {"crit": 0, "warn": 0, "info": 0} for c in CAT_LIB}
    for a in als:
        cat = TYPES_ALERTES.get(a["id"].split(":")[0], (None, None, None))[2]
        if cat in par_cat:
            par_cat[cat][a["niv"]] += 1
    if not DROITS_U["onglets"].get("documents"):
        par_cat.pop("FRAUDES", None)
    ordre_c = sorted(par_cat, key=lambda c: (-(par_cat[c]["crit"] * 100 + par_cat[c]["warn"] * 10 + par_cat[c]["info"]), CAT_LIB[c]))
    mx30 = max([sum(v.values()) for v in par_cat.values()] + [1])
    COL_N = {"crit": WA, "warn": "#E8B54A", "info": "#4FA3E0"}
    def barre30(c):
        v = par_cat[c]; tot = sum(v.values())
        seg = "".join(f'<i title="{n} {NIV_ALERTE[k][0].lower()}" style="flex:{n};background:{COL_N[k]}"></i>' for k, n in v.items() if n)
        return (f'<div style="display:grid;grid-template-columns:170px 1fr 40px;gap:14px;align-items:center;padding:9px 0;border-top:1px solid {LN};font-family:{FB};font-size:14px">'
                f'<span style="font-weight:700;color:{TX if tot else MU};letter-spacing:.06em">{CAT_LIB[c]}</span>'
                f'<span style="display:flex;height:14px;background:rgba(255,255,255,.05)"><span style="display:flex;gap:2px;width:{tot / mx30 * 100:.0f}%">{seg}</span></span>'
                f'<b style="text-align:right;font-family:{FH};font-size:16px;color:{TX if tot else MU}">{tot}</b></div>')
    leg30 = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:16px"><i style="width:10px;height:10px;background:{COL_N[k]}"></i>{NIV_ALERTE[k][0]}</span>'
                    for k in ("crit", "warn", "info"))
    mods["m30"] = panel(head("30", "ALERTES PAR CATÉGORIE", "EN COURS")
                        + f'<div style="margin-top:4px">{"".join(barre30(c) for c in ordre_c)}</div>'
                        + f'<div style="{MICRO};font-size:10px;margin-top:10px">{leg30}</div>', "", 1.2,
                        alert=any(v["crit"] for v in par_cat.values()))

    # 14 · suivi des alertes (proposition 01) : colonnes Nouvelles / Vues / Résolues, bande VUE / OK sur chaque carte ;
    # les clics sont transmis à Python par le composant de disposition (data-al-act / data-al-id)
    suivi = plus.get("alertes_suivi") or []
    n_suivi = len(suivi)
    n_nouv = sum(1 for _, et in suivi if et is None)

    def bouton_al(act: str, ident_al: str, lib: str, cuivre: bool) -> str:
        return (f'<span class="sd-al-b{" sd-al-ok" if cuivre else ""}" role="button" tabindex="0" data-al-act="{act}" data-al-id="{e(ident_al)}">'
                f'<i aria-hidden="true">{"✓" if cuivre else "◉"}</i>{lib}</span>')

    def carte14(a: dict, et) -> str:
        lib, col = NIV_ALERTE[a["niv"]]
        if et == "resolue":
            bande = bouton_al("rouvrir", a["id"], "ROUVRIR", True)
        else:
            bande = bouton_al("nouvelle" if et == "vue" else "vue", a["id"], "NOUVELLE" if et == "vue" else "VUE", False) + bouton_al("resolue", a["id"], "OK", True)
        return (f'<div class="sd-al-c" style="border-left-color:{col}"><div class="sd-al-t">'
                f'<div style="display:flex;justify-content:space-between;gap:6px"><span style="{MICRO};font-size:8.5px;color:{col}">{lib}</span>'
                f'<span style="font-family:{FB};font-size:11.5px;color:{MU}">{e(a["quand"])}</span></div>'
                f'<b>{e(a["titre"])}</b><span>{e(a["detail"])}</span></div><div class="sd-al-bande">{bande}</div></div>')

    cols14 = ""
    for et, titre, coul in ((None, "NOUVELLES", WA), ("vue", "VUES", "#E8B54A"), ("resolue", "RÉSOLUES", "#3FD08A")):
        lst = [a for a, x in suivi if x == et]
        cols14 += (f'<div class="sd-al-col"><div class="sd-al-h" style="border-bottom-color:{coul}"><span>{titre}</span><span>{len(lst)}</span></div>'
                   + ("".join(carte14(a, et) for a in lst) or f'<div class="sd-al-vide">—</div>') + '</div>')
    # 15 · niveaux d'accès (proposition 01) : utilisateurs par niveau (escalier) | contrôles → contrôles restreints
    nv15 = plus.get("niveaux")
    n15_users = nv15["n_users"] if nv15 else 0
    n15_rest = nv15["n_rest"] if nv15 else None
    if nv15:
        rep15, n_ctl15 = nv15["rep"], nv15["n_ctl"]
        mx15 = max(max(rep15.values()) if rep15 else 1, 1)
        p15 = n15_rest / max(n_ctl15, 1) * 100
        lab15 = lambda t, c=MU: f'<span style="font-family:{FH};font-size:9px;font-weight:700;letter-spacing:.18em;color:{c}">{t}</span>'
        big15 = lambda v, c=TX, sz=34: f'<span style="font-family:{FH};font-size:{sz}px;font-weight:700;letter-spacing:.02em;color:{c};line-height:1">{v}</span>'
        fmt15 = lambda n: f"{n:,}".replace(",", " ")
        marches15 = "".join(
            f'<div title="Niveau {nv} : {n} utilisateur{"s" if n > 1 else ""}" style="flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:3px;justify-content:flex-end;height:100%">'
            f'<span style="font-family:{FB};font-size:12px;font-weight:700;color:var(--m-tx, {TX})">{n}</span>'
            f'<span style="width:100%;height:{max(n / mx15 * 72, 3):.0f}px;background:{AC};opacity:{.45 + .55 * (i / max(len(rep15) - 1, 1)):.2f}"></span>'
            f'<span style="font-family:{FH};font-size:8.5px;color:{A2}">{nv}</span></div>'
            for i, (nv, n) in enumerate(rep15.items()))
        corps15 = (f'<div style="display:flex;gap:22px;margin-top:10px;flex-wrap:wrap">'
                   f'<div style="flex:1.2 1 320px;display:flex;gap:18px;align-items:stretch;padding-right:18px;border-right:1px solid {LN};min-width:0">'
                   f'<div style="display:flex;flex-direction:column;gap:8px;justify-content:center">{lab15("UTILISATEURS")}{big15(f"{n15_users}", TX, 46)}'
                   f'{lab15(f"{len(rep15)} NIVEAUX")}</div>'
                   f'<div style="flex:1;display:flex;gap:6px;align-items:flex-end;height:108px;min-width:0">{marches15}</div></div>'
                   f'<div style="flex:1.6 1 360px;display:flex;flex-direction:column;justify-content:center;gap:12px;min-width:0">'
                   f'<div style="display:flex;justify-content:space-between;align-items:flex-end;gap:16px">'
                   f'<div style="display:flex;flex-direction:column;gap:8px">{lab15("CONTRÔLES (CTL)")}{big15(fmt15(n_ctl15))}</div>'
                   f'<div style="display:flex;flex-direction:column;gap:8px;align-items:flex-end">{lab15("CONTRÔLES RESTREINTS", WA)}{big15(fmt15(n15_rest), WA)}</div></div>'
                   f'<div style="display:flex;align-items:center;gap:8px"><span style="flex:1;height:10px;background:{A2}"></span>'
                   f'<svg width="22" height="12" viewBox="0 0 22 12" aria-hidden="true"><path d="M0 6h18M13 1l5 5-5 5" fill="none" stroke="{MU}" stroke-width="1.5"/></svg>'
                   f'<span style="width:{max(p15 * 6, 4):.0f}%;min-width:10px;max-width:60%;height:10px;background:{WA}"></span></div>'
                   f'<span style="font-family:{FB};font-size:13px;color:var(--m-mu, {MU})">{fmt15(n15_rest)} contrôles sur {fmt15(n_ctl15)} sont limités par niveau ({p15:.1f} %)</span></div></div>')
    else:
        corps15 = empty("NIVEAUX INDISPONIBLES")
    mods["m15"] = panel(head("15", "NIVEAUX D’ACCÈS", "") + corps15, "", 1.3)

    mods_b, res_b = modules_base(plus.get("base"))
    mods.update(mods_b)
    h17 = plus.get("histo")
    n17 = 0 if h17 is None else len(h17)
    n17_cours = 0 if h17 is None or h17.empty else int((h17["Fin"].fillna("") == "").sum())
    def _dt17(v, jour_ref=None):
        v = str(v or "").replace("T", " ")
        if len(v) < 16:
            return v
        j, h = f"{v[8:10]}/{v[5:7]}", v[11:16]
        return h if jour_ref == j else f"{j} {h}"
    if h17 is not None and not h17.empty:
        etats17 = plus.get("etats_alertes") or {}
        g17 = "grid-template-columns:14px 92px 80px minmax(0,1.1fr) minmax(0,1fr) 78px"
        suivi17 = {"": ("NOUVELLE", WA), "vue": ("VUE", "#E8B54A"), "resolue": ("RÉSOLUE", "#3FD08A"), "fin": ("TERMINÉE", MU)}
        lignes17 = []
        for r in h17.itertuples(index=False):
            col = NIV_ALERTE.get(r.Gravité, ("", MU))[1]
            deb = _dt17(r.Début)
            en_cours = not str(r.Fin or "")
            fin = (f'<span style="font-family:{FB};font-size:13px;font-weight:700;color:{WA}">en cours</span>' if en_cours else
                   f'<span style="font-family:{FB};font-size:13px;color:var(--m-mu, {MU})">{e(_dt17(r.Fin, deb[:5]))}</span>')
            et = etats17.get(r.id) or ("" if en_cours else "fin")
            lab, cl = suivi17.get(et, suivi17[""])
            try:
                age = (datetime.now() - datetime.fromisoformat(str(r.Début).replace(" ", "T")[:19])).days
            except Exception:
                age = 0
            lignes17.append(
                f'<div class="h17-l" data-niv="{e(r.Gravité)}" data-age="{age}" style="display:grid;{g17};gap:10px;align-items:center;padding:8px 4px;border-top:1px solid var(--m-ln, {LN})">'
                f'<span style="width:8px;height:8px;border-radius:50%;background:{col}"></span>'
                f'<span style="font-family:{FB};font-size:13px;color:var(--m-mu, {MU})">{e(deb)}</span>{fin}'
                f'<span style="font-family:{FB};font-size:14px;font-weight:700;color:var(--m-tx, {TX});overflow:hidden;text-overflow:ellipsis">{e(r.Alerte)}</span>'
                f'<span style="font-family:{FB};font-size:13px;color:var(--m-mu, {MU});overflow:hidden;text-overflow:ellipsis">{e(r.Détail)}</span>'
                f'<span style="{MICRO};font-size:9px;color:{cl}">{lab}</span></div>')
        ent17 = (f'<div style="display:grid;{g17};gap:10px;padding:0 4px 6px">'
                 + "".join(f'<span style="{MICRO};font-size:9px">{x}</span>' for x in ("", "DÉBUT", "FIN", "ALERTE", "DÉTAIL", "SUIVI")) + '</div>')
        csv17 = h17.drop(columns=["id"]).assign(Gravité=h17["Gravité"].map(lambda n: NIV_ALERTE.get(n, (n, ""))[0]),
                                                Fin=h17["Fin"].replace("", "en cours")).to_csv(index=False, sep=";")
        btn17 = (f'<button type="button" class="sd-csv17" data-csv-nom="historique_alertes.csv" data-csv="{e(csv17)}" '
                 f'style="cursor:pointer;background:none;border:1px solid {AC};color:{AC};{MICRO};font-size:9px;color:{AC};padding:4px 9px">CSV</button>')
        def _stats17(jours: int):
            d = h17.copy()
            d["_deb"] = pd.to_datetime(d["Début"].astype(str).str.replace("T", " ").str[:19], errors="coerce")
            d["_fin"] = pd.to_datetime(d["Fin"].astype(str).str.replace("T", " ").str[:19], errors="coerce")
            d = d[d["_deb"] >= datetime.now() - pd.Timedelta(days=jours)]
            dur = (d["_fin"] - d["_deb"]).dropna().dt.total_seconds() / 60
            m = float(dur.mean()) if len(dur) else None
            moy = "—" if m is None else (f"{m:.0f} MIN" if m < 120 else f"{m / 60:.1f} H".replace(".", ","))
            return (f"{len(d)}", f"{int(d['_fin'].isna().sum())}",
                    f"{int(sum(etats17.get(i) == 'resolue' for i in d['id']))}", moy)
        s7, s30 = _stats17(7), _stats17(30)
        cpt17 = "".join(
            f'<div style="flex:1;min-width:0;background:rgba(255,255,255,.04);padding:9px 14px;border-top:2px solid {c}">'
            f'<div class="h17-k" data-l7="{l.replace("30", "7")}" data-l30="{l}" style="{MICRO};font-size:9px">{l}</div>'
            f'<div class="h17-v" data-v7="{s7[i]}" data-v30="{s30[i]}" style="font-family:{FH};font-size:24px;font-weight:700;color:var(--m-tx, {TX});line-height:1.2">{s30[i]}</div></div>'
            for i, (l, c) in enumerate((("TOTAL 30 J", AC), ("EN COURS", WA), ("RÉSOLUES", "#3FD08A"), ("DURÉE MOYENNE", "#6FA8DC"))))
        puce = lambda t, a, v, on: (f'<span role="button" tabindex="0" data-{a}="{v}" class="h17-b{" on" if on else ""}">{t}</span>')
        filt17 = (f'<div style="display:flex;gap:6px;margin:10px 0 2px;flex-wrap:wrap">'
                  + puce("TOUTES", "h17-f", "tout", True) + puce("CRITIQUES", "h17-f", "crit", False)
                  + puce("ATTENTION", "h17-f", "warn", False) + puce("INFO", "h17-f", "info", False)
                  + '<span style="flex:1"></span>' + puce("7 J", "h17-p", "7", False) + puce("30 J", "h17-p", "30", True) + '</div>')
        style17 = (f'<style>.h17-b{{cursor:pointer;user-select:none;{MICRO};font-size:9px;padding:6px 11px;border:1px solid var(--m-ln, {LN})}}'
                   f'.h17-b:hover{{color:var(--m-tx, {TX})}}.h17-b.on{{background:{AC};border-color:{AC};color:{SF}}}.h17-l.h17-cache{{display:none !important}}</style>')
        corps17 = (f'{style17}<div class="h17" style="display:flex;flex-direction:column;min-height:0;flex:1">'
                   f'<div style="display:flex;gap:8px;margin-top:10px">{cpt17}</div>{filt17}'
                   f'<div style="margin-top:8px">{ent17}</div><div class="sd-scroll">{"".join(lignes17)}</div></div>')
    else:
        btn17 = ""
        corps17 = empty("AUCUNE ALERTE ENREGISTRÉE")
    mods["m17"] = panel(head("17", "HISTORIQUE DES ALERTES", f'<span style="display:inline-flex;gap:10px;align-items:center">{btn17}</span>') + corps17, "", 1.4)

    nvu = plus.get("niv_users")
    mods["m16"] = panel(head("16", "SYNTHÈSE PAR UTILISATEUR", "CONTRÔLES VISIBLES / MODIFIABLES")
                        + (f'<div class="sd-scroll" style="margin-top:8px">{nvu["html"]}</div>' if nvu else empty("NIVEAUX INDISPONIBLES")), "", 1.35)

    mods["m14"] = panel(head("14", "SUIVI DES ALERTES", lien.replace("sd-goto-alertes", "sd-goto-alertes"))
                        + (f'<div class="sd-scroll" style="margin-top:8px"><div class="sd-al-cols">{cols14}</div></div>' if suivi else
                           f'<div style="margin-top:10px;border-left:3px solid #3FD08A;padding:10px 12px;background:rgba(255,255,255,.04);'
                           f'font-family:{FB};font-size:15px;font-weight:700;color:{TX}">Aucune alerte en ce moment</div>'), "", 1.25)

    ordre = ordre or MODULES_VUE
    masques = set(masques or [])
    visibles = [k for k in MODULES_VUE if edit or k not in masques]
    if seulement is not None:                  # onglet de catégorie : seulement les modules rangés dans cet onglet
        visibles = [k for k in MODULES_VUE if k in seulement]
        if not visibles:
            return ""
    cats = cats or {}
    if not visibles:
        return tdb_vide()
    # les modules restent toujours dans le même ordre dans le code HTML ; leur place à l'écran vient de « order »,
    # que le glisser-déposer modifie directement dans la page. En mode réorganisation, les modules masqués restent
    # visibles en grisé, avec un bouton pour les réafficher.
    couleurs = couleurs or {}
    largeurs = largeurs or {}
    hauteurs = hauteurs or {}
    span = lambda k: largeurs.get(k, SPAN[k])
    rows = lambda k: hauteurs.get(k, 0)
    positions = positions or {}
    place = lambda k: (f' data-c="{positions[k][0]}" data-r="{positions[k][1]}"', f"--c:{positions[k][0]};--r:{positions[k][1]};") \
        if k in positions else ("", "")

    def larg(k: str) -> str:   # poignée d'étirement (mode disposition) : coin bas-droit, aimantée aux cases de la grille
        if not edit:
            return ""
        return (f'<span class="sd-rs" role="slider" tabindex="0" aria-label="Étirer le module" '
                f'title="Étirer pour agrandir ou réduire (aimanté aux cases)" data-size="{span(k)} × {rows(k) or "AUTO"}"></span>')

    def themable(h: str) -> str:
        # couleurs écrites dans les styles → variables du thème du module (les attributs SVG sont repris par le CSS global)
        for var, hexa in (("--m-bg", SF), ("--m-ac", AC), ("--m-tx", TX), ("--m-mu", MU), ("--m-ln", LN), ("--m-wa", WA), ("--m-a2", A2)):
            h = re.sub(rf'(?<!=")(?<![\w-]){hexa}', f"var({var},{hexa})", h)
        return h

    def pal(k: str) -> str:   # pastille de couleur + palette (mode disposition)
        if not edit:
            return ""
        cur = couleurs.get(k, "ARDOISE")
        sw = lambda t, cls: (f'<span class="{cls}" style="background:linear-gradient(135deg,{THEMES[t][0]} 0 70%,{THEMES[t][1]} 70% 100%)"></span>')
        sombres = [t for t in THEMES if not est_clair(THEMES[t][0])]
        clairs = [t for t in THEMES if est_clair(THEMES[t][0])]
        bouton = lambda t: (f'<button type="button" class="sd-sw{" sd-on" if t == cur else ""}" data-theme="{t}" data-vars="{theme_vars(t)}" '
                            f'title="{t.capitalize()}" aria-label="{t.capitalize()}">{sw(t, "sd-dot")}</button>')
        return (f'<button type="button" class="sd-col" title="Couleur du module" aria-label="Couleur du module">{sw(cur, "sd-dot")}</button>'
                f'<div class="sd-pal" role="menu"><span class="sd-pal-t">COULEUR DU MODULE</span><div class="sd-pal-l">'
                + '<span class="sd-pal-s">FONDS SOMBRES · TEXTE CLAIR</span>' + "".join(bouton(t) for t in sombres)
                + '<span class="sd-pal-s">FONDS CLAIRS · TEXTE FONCÉ</span>' + "".join(bouton(t) for t in clairs)
                + '</div></div>')

    # vue réduite de chaque module (affichée à la place du contenu quand le module est trop petit pour tout montrer)
    pic = f"{hours[vals.index(max(vals))]:02d}H" if any(vals) else "—"
    resume = {
        "k1": (str(n_users), "PROFILS", "", False),
        "k2": (f"{n_sess}", "SESSIONS", f"{n_ghost} FANTÔME(S)" if n_ghost else "", n_ghost > 0),
        "k3": (f"{n_locks}", "VERROUS", f"{n_orph} ORPHELIN(S)" if n_orph else "", n_orph > 0),
        "m04": (f"{n_sess}", "CONNECTÉS", "", False),
        "m05": (f"{n_locks}", "DOCUMENTS", f"{n_orph} ORPHELIN(S)" if n_orph else "", n_orph > 0),
        "m06": (pic, "PIC DE CONNEXION", "", False),
        "m07": (f"{n_ventes}", "VENTES DU JOUR", f"{n_nc} NOTE(S) DE CRÉDIT" if n_nc else "", False),
        "m08": (str(len(ua)) if ua is not None else "—", "UTILISATEURS ACTIFS", "", False),
        "m09": (str(n_vers), "VERSIONS", "PAS À JOUR" if n_vers > 1 else "", n_vers > 1),
        "m10": (pic_cal, "PIC DE LA SEMAINE", "", False),
        "m11": (f"{n_devis}", "DEVIS SUR 30 JOURS", "", False),
        "m12": (f"{n_ev}", "ÉVÉNEMENTS DU JOUR", "", False),
        "m13": (f"{n_al}", "ALERTES EN COURS", f"{n_crit} CRITIQUE(S)" if n_crit else "", n_crit > 0),
        "m14": (f"{n_nouv}", "ALERTES NOUVELLES", f"{n_suivi} AU TOTAL", n_nouv > 0),
        "m15": (f"{n15_rest}" if n15_rest is not None else "—", "CONTRÔLES RESTREINTS", f"{n15_users} UTILISATEURS" if n15_users else "", False),
        **res_b,
        "m17": (f"{n17_cours}", "ALERTES EN COURS", f"{n17} DANS L’HISTORIQUE", n17_cours > 0),
        "m16": (f"{(plus.get('niv_users') or {}).get('n', 0)}", "UTILISATEURS", f"{(plus.get('niv_users') or {}).get('bloques', 0)} AVEC BLOCAGES", False),
        "m24": (f"{n_annul}", "TICKETS TOUCHÉS", f"{n_suppr} TICKET(S) SUPPRIMÉ(S)" if n_suppr else "", n_suppr > 0),
        "m25": (f"{len(fr['users']) if fr is not None else 0}", "UTILISATEURS", "AVEC ANNULATIONS", False),
        "m30": (f"{n_al}", "ALERTES EN COURS", f"{sum(1 for v in par_cat.values() if sum(v.values()))} CATÉGORIE(S)", n_crit > 0),
        "m29": (f"{n_tot}", "CHAMPS MODIFIÉS", f"{n_inhab} INHABITUELLE(S)" if n_inhab else "", n_inhab > 0),
        "m26": (f"{n_pra + n_art}", "PRIX ANORMAUX", f"{n_pra} SOUS PRIX D’ACHAT" if n_pra else "", n_pra > 0),
    }
    titres = {"m30": "30", "m24": "24", "m25": "25", "m26": "26", "m29": "29", "k1": "01", "k2": "02", "k3": "03", "m04": "04", "m05": "05", "m06": "06", "m07": "07", "m08": "08", "m09": "09", "m10": "10", "m11": "11", "m12": "12", "m13": "13", "m14": "14", "m15": "15", "m16": "16", "m17": "17", "m18": "18", "m19": "19", "m20": "20", "m21": "21", "m22": "22", "m23": "23"}

    def sum_html(k: str) -> str:
        v, lab, sub, alerte = resume[k]
        return (f'<div class="sd-sum{" sd-sum-a" if alerte else ""}" aria-hidden="true">'
                f'<span class="sd-sum-l"><b>{titres[k]}</b> {e(lab)}</span><span class="sd-sum-n">{e(v)}</span>'
                + (f'<span class="sd-sum-s">{e(sub)}</span>' if sub else "") + '</div>')

    # hauteur estimée (en cases de 56 px) avant la mesure exacte faite dans la page
    est = {"m30": 5, "m24": 14, "m25": 6, "m26": 7, "m29": 11, "k1": 3, "k2": 3, "k3": 3, "m06": 5, "m07": 5, "m08": 5, "m09": 4, "m10": 6, "m11": 6, "m12": 7, "m13": 5, "m14": 10, "m15": 4, "m16": 8, "m17": 7, "m18": 5, "m19": 6, "m20": 5, "m21": 7, "m22": 7, "m23": 6,
           "m04": max(3, math.ceil((180 + 38 * min(n_sess, 12)) / 56)) if n_sess else 3,
           "m05": max(3, math.ceil((106 + 96 * min(n_locks, 10)) / 56)) if n_locks else 3}

    # requêtes SQL derrière chaque module (mode disposition) : bouton SQL + texte caché, ouvert dans une fenêtre par le composant
    SQL_MOD = {"m24": ["fraudes"], "m25": ["fraudes_u"], "m26": ["prix"], "m29": ["audit", "audit_d"], "k1": ["profils"], "k2": ["sessions", "spids"], "k3": ["locks"], "m04": ["sessions", "spids"],
               "m05": ["locks"], "m06": ["log"] if log_h and log_h[0] else ["sessions"],
               "m07": ["ventes"], "m08": ["actifs"], "m09": ["sessions"], "m10": ["calendrier"], "m11": ["devis"], "m12": ["activite", "locks"], "m13": ["sessions", "locks"], "m14": ["sessions", "locks"], "m15": ["niveau"], "m16": ["niveau", "sessions"], **{m: ["base"] for m in ("m18", "m19", "m20", "m21", "m22", "m23")}}

    def sql_btn(k: str) -> str:
        if not edit:
            return ""
        txt = "\n\n".join(SQL_TRACE[c] for c in SQL_MOD.get(k, []) if c in SQL_TRACE) or "-- aucune requête enregistrée"
        return (f'<button type="button" class="sd-sqlb" title="Voir la requête SQL de ce module" aria-label="Voir la requête SQL" '
                f'data-titre="MODULE {titres[k]}" data-sql="{e(txt).replace(chr(10), "&#10;")}">SQL</button>')

    def ms_chip(k: str) -> str:   # temps de chargement du module (somme de ses sources), mode disposition
        if not edit:
            return ""
        src = list(dict.fromkeys(SQL_MOD.get(k, []) + {"m13": ["alertes"], "m14": ["alertes"], "m16": ["niv_users"],
                                                      "m17": ["histo", "alertes"], "m25": ["fraudes"]}.get(k, [])))
        vus = [TEMPS[c] for c in src if c in TEMPS]
        if not vus:
            return ""
        ms = sum(vus)
        niv = "ok" if ms < 300 else ("moy" if ms < 1000 else "lent")
        txt = f"{ms:.0f} ms" if ms < 1000 else f"{ms / 1000:.1f} s".replace(".", ",")
        det = " + ".join(f"{c} {TEMPS[c]:.0f} ms" for c in src if c in TEMPS)
        return f'<span class="sd-ms sd-ms-{niv}" title="Temps de chargement : {e(det)}">⏱ {txt}</span>'

    def cat_btn(k: str) -> str:   # menu des onglets où le module apparaît aussi (mode disposition)
        if not edit:
            return ""
        caches = set(masques_tdb if masques_tdb is not None else masques)
        mes = (["tdb"] if k not in caches else []) + cats.get(k, [])
        opts = "".join(f'<button type="button" class="sd-cato{" sd-on" if c in mes else ""}{" sd-cato-tdb" if c == "tdb" else ""}" role="menuitemcheckbox" '
                       f'aria-checked="{"true" if c in mes else "false"}" data-cat="{c}"><span class="sd-cato-c"></span>{lib}</button>'
                       for c, lib in [("tdb", "TABLEAU DE BORD")] + CATEGORIES)
        return (f'<button type="button" class="sd-catb" title="Onglets où ce module apparaît" aria-label="Catégories du module">'
                f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12V4h8l10 10-8 8z" fill="none" stroke="currentColor" stroke-width="2.2" '
                f'stroke-linejoin="round"/><circle cx="7.5" cy="8.5" r="1.6" fill="currentColor"/></svg><b>{len(mes) or ""}</b></button>'
                f'<div class="sd-catm" role="menu"><span class="sd-pal-t">AFFICHER DANS</span>{opts}</div>')

    eye = (lambda k: "") if seulement is not None else (lambda k: f'<button type="button" class="sd-eye" title="{"Réafficher" if k in masques else "Masquer"} ce module" '
                     f'aria-label="Masquer ou réafficher le module">{OEIL.replace("<svg ", '<svg class="o1" ')}{OEIL_OFF.replace("<svg ", '<svg class="o2" ')}</button>') if edit else (lambda k: "")
    return (f'<section class="sd-grid{" sd-edit" if edit else ""}" data-vue="{vue}">'
            + "".join(f'<div class="sd-mod{" sd-off" if k in masques and seulement is None else ""}" data-mod="{k}" data-theme="{couleurs.get(k, "ARDOISE")}" '
                      f'data-cats="{",".join(cats.get(k, []))}" data-tdb="{0 if k in set(masques_tdb if masques_tdb is not None else masques) else 1}" '
                      f'data-span="{span(k)}" data-rows="{rows(k)}"{place(k)[0]} draggable="{"true" if edit else "false"}" '
                      f'style="--span:{span(k)};--rows:{rows(k)};--est:{est[k]};{place(k)[1]}order:{ordre.index(k)};{theme_vars(couleurs.get(k, "ARDOISE"))}">'
                      f'{themable(mods[k])}{sum_html(k)}{eye(k)}{pal(k)}{sql_btn(k)}{ms_chip(k)}{cat_btn(k)}{larg(k)}</div>' for k in visibles)
            + '</section>')


_tile = (f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160">'
         f'<path d="M0 .5H160M.5 0V160" stroke="{GRID}" stroke-width="1"/>'
         f'<path d="M0 .75H8M152 .75H160M.75 0V8M.75 152V160" stroke="{MARK}" stroke-width="1.5"/></svg>')
PLAN_TILE = "data:image/svg+xml;utf8," + quote_plus(_tile).replace("+", "%20")
ICONE_GRILLE = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect x="3" y="3" width="8" height="8" fill="#E8ECF0"/>'
    '<rect x="13" y="3" width="8" height="5" fill="none" stroke="#E8ECF0" stroke-width="2"/><rect x="13" y="10" width="8" height="11" fill="#E8ECF0"/>'
    '<rect x="3" y="13" width="8" height="8" fill="none" stroke="#E8ECF0" stroke-width="2"/></svg>').replace("+", "%20")   # icône du bouton DISPOSITION
ICONE_ARRET = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#E08A4A" stroke-width="2.2" stroke-linecap="round">'
    '<path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/></svg>').replace("+", "%20")   # icône du bouton de déconnexion
ICONE_ARRET_B = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round">'
    '<path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/></svg>').replace("+", "%20")   # icône blanche (boutons cuivre de l'en-tête)
ICONE_OEIL = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#E8ECF0" stroke-width="2">'
    '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>').replace("+", "%20")
ICONE_OK = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="3" stroke-linecap="square">'
    '<path d="M4 12l5 5L20 6"/></svg>').replace("+", "%20")
ICONE_REGLAGES = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#E08A4A" stroke-width="2" stroke-linecap="square">'
    '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>').replace("+", "%20")
_icon = chevrons(100, TX, AC, 9).replace('aria-hidden="true" ', 'xmlns="http://www.w3.org/2000/svg" ')
TAB_ICON = "data:image/svg+xml;utf8," + quote_plus(_icon).replace("+", "%20")


def show(markup: str):
    """Affiche du HTML brut. st.html() filtre les <svg> (jauges) et les <link> (polices) :
    on passe donc par st.markdown en autorisant le HTML."""
    if THEME_UI == "WORKSPACE":
        markup = re.sub(r"#(?:262F3A|2B3542|273140|2B3540|141A21|181E25|10151A|5A6573|E8ECF0|C9742F)\b",
                        lambda m: REMAP_WS[m.group(0).upper()], markup, flags=re.I)
        # cases sombres translucides des modules ardoise → gris clair ; voiles blancs (invisibles sur blanc) → voiles gris
        markup = markup.replace("background:rgba(0,0,0,.18)", "background:#F1F3F4")
        markup = re.sub(r"background:rgba\(255,255,255,(\.0\d)\)", r"background:rgba(32,33,36,\1)", markup)
    st.markdown(markup, unsafe_allow_html=True)

def splash_html() -> str:
    """Écran de démarrage (joué une seule fois, à l'ouverture), dans une page à part (iframe plein écran) pour
    pouvoir dessiner la grille en continu : les 3 flèches du logo se tracent puis lancent le sonar ; la grille du plan,
    posée en perspective comme un sol, est soulevée par deux vagues 3D. Les lignes restent des courbes continues
    (recalculées à chaque image) et les croix lancent un flash blanc au sommet de la vague. Puis le nom apparaît
    et l'écran s'efface au bout d'environ 6 s."""
    pts = ["10,14 50,48 90,14", "22,36 50,60 78,36", "34,58 50,72 66,58"]
    ws = THEME_UI == "WORKSPACE"
    # couleurs du logo : blanc, gris, cuivre sur fond ardoise ; en thème Workspace, celles du logo de l'en-tête (foncé, gris, cuivre)
    cols, ops = (["#202124", "#80868B", AC] if ws else ["#F4F6F8", "#A9B0B8", AC]), [1, 1, 1]
    chev = ('<svg width="130" height="130" viewBox="0 0 100 100" role="img" aria-label="Logo Sonde" style="overflow:visible">'
            + "".join(
                f'<polyline class="snd-c" points="{p}" fill="none" stroke="{c}" stroke-width="7" stroke-opacity="{o}" '
                f'stroke-linejoin="miter" stroke-linecap="butt" stroke-miterlimit="10" '
                f'style="animation-delay:{0.1 + i * 0.3:.2f}s,{1.25 + i * 0.15:.2f}s,{1.7 + i * 0.15:.2f}s,{4.75 + i * 0.05:.2f}s"/>'
                for i, (p, c, o) in enumerate(zip(pts, cols, ops)))
            + '</svg>')
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Michroma&family=Rajdhani:wght@500;600;700&family=Roboto:wght@400;500;700&display=swap');
html {{ margin:0; height:100%; overflow:hidden; background:transparent; }}
body {{ margin:0; height:100%; overflow:hidden; background:{BG}; }}
/* tout reste figé tant que la police n'est pas chargée, puis le dessin (JS) et les animations (CSS) partent ensemble */
body:not(.go), body:not(.go) * {{ animation-play-state:paused !important; }}
.snd {{ position:fixed; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:16px; padding-bottom:70px; }}
canvas {{ position:fixed; inset:0; width:100%; height:100%; }}
.fade {{ position:fixed; inset:0; pointer-events:none; background:radial-gradient(ellipse at 50% 58%,transparent 32%,{BG} 76%); }}
.top {{ position:fixed; top:22px; left:28px; right:28px; display:flex; justify-content:space-between;
  font-family:{FB}; font-size:12px; font-weight:700; letter-spacing:.22em; color:{HM}; }}
.logo, .name, .sub {{ position:relative; }}
/* pas de fond derrière le logo : une ombre fine garde le chevron blanc lisible sur le fond clair */
.logo svg {{ filter:{'none' if ws else 'drop-shadow(0 1px 1.5px rgba(31,39,48,.45))'}; }}
/* fin : les trois flèches avancent vers l'écran dans un éclair blanc, le nom s'efface, puis la page (connexion) apparaît */
/* éclair sur l'ensemble du logo, puis chaque flèche part vers l'écran à son tour (décalage de 0,05 s), énorme zoom jusqu'à disparaître */
.logo {{ animation:sndeclair .4s ease-out 4.7s forwards; z-index:5; }}
@keyframes sndeclair {{ 0% {{ filter:none; }} 20% {{ filter:brightness(2.2) drop-shadow(0 0 14px #FFFFFF) drop-shadow(0 0 4px #FFFFFF); }}
  100% {{ filter:brightness(2) blur(4px) drop-shadow(0 0 28px #FFFFFF); }} }}
@keyframes sndavance {{ 0% {{ transform:none; opacity:1; stroke:#FFFFFF; stroke-opacity:1; }} 18% {{ transform:scale(1.2); opacity:1; stroke:#FFFFFF; stroke-opacity:1; }}
  65% {{ transform:scale(14); opacity:.9; stroke:#FFFFFF; stroke-opacity:1; }} 100% {{ transform:scale(40); opacity:0; stroke:#FFFFFF; stroke-opacity:1; }} }}
.name, .sub {{ animation-fill-mode:both; }}
.bye .name, .bye .sub {{ opacity:0; transition:opacity .3s; }}
.snd-c {{ stroke-dasharray:140; transform-box:view-box; transform-origin:50px 52px;
  animation:snddraw .6s cubic-bezier(.2,.8,.2,1) both, sndflash .22s linear both, sndflash .22s linear both,
            sndavance .3s cubic-bezier(.6,0,.9,.4) forwards; }}
@keyframes snddraw {{ from {{ opacity:0; transform:translateY(-16px); stroke-dashoffset:140; }} to {{ opacity:1; transform:none; stroke-dashoffset:0; }} }}
@keyframes sndflash {{ 0%,100% {{ filter:none; }} 35%,60% {{ stroke:#FFFFFF; stroke-opacity:1; filter:drop-shadow(0 0 6px #FFFFFF) drop-shadow(0 0 2px #FFFFFF); }} }}
.name {{ margin:0; font-family:'Michroma',sans-serif; font-size:54px; font-weight:700; line-height:1.1; color:{HX};
  animation:sndname .8s cubic-bezier(.2,.8,.2,1) 3.0s both, sndsort .35s ease-in 4.75s forwards; }}
@keyframes sndsort {{ to {{ opacity:0; transform:translateY(10px); }} }}
@keyframes sndname {{ from {{ opacity:0; letter-spacing:1.1em; }} to {{ opacity:1; letter-spacing:.22em; }} }}
.sub {{ margin:0; font-family:{FB}; font-size:14px; font-weight:700; letter-spacing:.32em; color:{HM};
  animation:sndsub .4s ease-out 3.6s both, sndsort .35s ease-in 4.75s forwards; }}
@keyframes sndsub {{ from {{ opacity:0; transform:translateY(8px); }} to {{ opacity:1; transform:none; }} }}
</style></head><body>
<canvas id="g" aria-hidden="true"></canvas><div class="fade" aria-hidden="true"></div>
<div class="snd" role="status" aria-label="Démarrage de Sonde">
<div class="top"><span>SYS.SONDE // SONAR</span><span>SONDE BY QITO · LECTURE SEULE</span></div>
<div class="logo">{chev}</div>
<h1 class="name">SONDE</h1>
<p class="sub">CONTRÔLE DE LA BASE <span style="color:{HA}">MERCATOR</span></p>
</div>
<script>
(() => {{
  const cv = document.getElementById('g'), ctx = cv.getContext('2d');
  const reduce = false;   // joué même si Windows a coupé les animations (Windows Server, bureau à distance)
  // grille de 2240 x 1280 px (maille 160) : assez grande pour couvrir l'écran une fois à plat
  const NC = 15, NR = 9, STEP = 160, PW = (NC - 1) * STEP, PH = (NR - 1) * STEP;
  const CX = PW / 2, CY = PH / 2, RMAX = Math.hypot(CX, CY) * .62;
  const PERSP = 900, SPEED = 64 / 0.09;                 // vitesse de la vague : 64 px pour 0,09 s
  const WAVES = [1.55, 2.45], DUR = 1.3, AMP = 46, SAMPLE = 10;
  const T1 = 1e9, T2 = 1e9 + 1, END = 5.6;             // pas de transition : le sol reste en perspective, l'écran s'efface à 5,6 s
  const C_FLOOR = [110, 119, 129], C_LINE = [184, 189, 196], C_MARK = [110, 119, 129];   // {MARK} / {GRID}
  let W = 0, H = 0, dpr = 1;
  function size() {{ dpr = devicePixelRatio || 1; W = innerWidth; H = innerHeight;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }}
  addEventListener('resize', size); size();
  const ease = u => u < .5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
  const lerp = (a, b, u) => a + (b - a) * u;
  // caméra fixe : sol incliné à 62° vu depuis (50 %, 30 %)
  let th, zf = 1, oyf, cyf, pT = 0;
  function camera(t) {{
    pT = Math.max(0, Math.min(1, (t - T1) / (T2 - T1)));
    const u = ease(pT);
    th = lerp(62, 0, u) * Math.PI / 180; oyf = lerp(.3, .5, u); cyf = lerp(.6, .5, u);
  }}
  // profil de la vague : monte à 30 %, creux à 60 %, revient à 0
  function prof(u) {{
    if (u <= 0 || u >= 1) return 0;
    if (u < .3) return AMP * Math.sin(u / .3 * Math.PI / 2);
    if (u < .6) return AMP - (AMP + 14) * (1 - Math.cos((u - .3) / .3 * Math.PI)) / 2;
    return -14 * (1 + Math.cos((u - .6) / .4 * Math.PI)) / 2;
  }}
  function lift(x, y, t) {{
    const d = Math.hypot(x - CX, y - CY); let z = 0, crest = 0;
    for (const w of WAVES) {{ const u = (t - w - d / SPEED) / DUR; z += prof(u); if (u > .08 && u < .2) crest = 1; }}
    return [z * (1 - pT), crest && pT < .2];
  }}
  function floorOp(x, y) {{
    const d = Math.hypot(x - CX, y - CY);
    const o = Math.max(0, .55 * (1 - d / RMAX) + .1);
    return o * Math.pow(Math.max(0, Math.min(1, (y - CY + 480) / 480)), 1.5);   // 0 tout au fond : pas de ligne nette en haut
  }}
  // opacité de la grille plate de la page : fondu sur les côtés (mêmes paliers que le masque CSS)
  function sideOp(sx) {{
    const u = sx / W;
    if (u <= 0 || u >= 1) return 0;
    const v = u > .5 ? 1 - u : u;
    return v < .1 ? v / .1 * .25 : v < .3 ? .25 + (v - .1) / .2 * .75 : 1;
  }}
  function proj(x, y, z) {{
    const X = x - CX, Y = y - CY;
    const y2 = Y * Math.cos(th) - z * Math.sin(th), z2 = Y * Math.sin(th) + z * Math.cos(th);
    const ox = W * .5, oy = H * oyf, cx = W * .5, cy = H * cyf, px = cx + X, py = cy + y2, k = PERSP / (PERSP - z2);
    const sx = ox + (px - ox) * k, sy = oy + (py - oy) * k;
    return [cx + (sx - cx) * zf, cy + (sy - cy) * zf];
  }}
  function rgb(a, b, u) {{ return `rgb(${{Math.round(lerp(a[0], b[0], u))}},${{Math.round(lerp(a[1], b[1], u))}},${{Math.round(lerp(a[2], b[2], u))}})`; }}
  function line(x0, y0, x1, y1, t) {{
    const n = Math.round(Math.hypot(x1 - x0, y1 - y0) / SAMPLE); let prev = null;
    ctx.strokeStyle = rgb(C_FLOOR, C_LINE, pT);
    for (let i = 0; i <= n; i++) {{
      const x = x0 + (x1 - x0) * i / n, y = y0 + (y1 - y0) * i / n, [z] = lift(x, y, t), p = proj(x, y, z);
      if (prev) {{
        const of = Math.min(1, floorOp(x, y) * (1 + Math.max(0, z) / AMP * 2.2));
        ctx.globalAlpha = lerp(of, sideOp(p[0]), pT);
        if (ctx.globalAlpha > .01) {{ ctx.beginPath(); ctx.moveTo(prev[0], prev[1]); ctx.lineTo(p[0], p[1]); ctx.stroke(); }}
      }}
      prev = p;
    }}
  }}
  function cross(x, y, t) {{
    const [z, crest] = lift(x, y, t), [sx, sy] = proj(x, y, z), k = 8 * lerp(1.12, 1, pT);
    const of = Math.min(1, floorOp(x, y) * (1 + Math.max(0, z) / AMP * 2.2)), o = lerp(of, sideOp(sx), pT);
    if (o < .01) return;
    if (crest && o > .05) {{                       // flash blanc au sommet de la vague
      ctx.save(); ctx.globalAlpha = Math.min(1, o + .5); ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(31,39,48,.35)';
      ctx.beginPath(); ctx.moveTo(sx - k, sy); ctx.lineTo(sx + k, sy); ctx.moveTo(sx, sy - k); ctx.lineTo(sx, sy + k); ctx.stroke();
      ctx.shadowColor = '#FFFFFF'; ctx.shadowBlur = 12; ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 1.8;
      ctx.beginPath(); ctx.moveTo(sx - k, sy); ctx.lineTo(sx + k, sy); ctx.moveTo(sx, sy - k); ctx.lineTo(sx, sy + k); ctx.stroke();
      ctx.restore(); return;
    }}
    ctx.globalAlpha = o; ctx.lineWidth = 1.5; ctx.strokeStyle = rgb(C_MARK, C_MARK, 0);
    ctx.beginPath(); ctx.moveTo(sx - k, sy); ctx.lineTo(sx + k, sy); ctx.moveTo(sx, sy - k); ctx.lineTo(sx, sy + k); ctx.stroke();
  }}
  function bye() {{                                 // fin de l'écran de démarrage : il s'efface par-dessus la page
    document.body.classList.add('bye');
    try {{ const f = window.frameElement; if (f) {{ f.style.transition = 'opacity .45s ease-in'; f.style.opacity = '0';
      setTimeout(() => {{ f.style.visibility = 'hidden'; }}, 500); }} }} catch (e) {{}}
    // recale les animations de la page (écran de connexion ou cascade, retardées de 6,1 s) sur la fin réelle de cet écran :
    // elles démarrent une fois le fondu terminé, jamais pendant que le logo du démarrage est encore visible
    try {{ window.parent.document.getAnimations().forEach(a => {{
      const t = a.effect && a.effect.getTiming ? a.effect.getTiming() : null;
      if (t && t.delay >= 6000 && a.effect.target !== window.frameElement) a.currentTime = 5600;
    }}); }} catch (e) {{}}
  }}
  let t0 = null, done = false;
  function frame(now) {{
    if (t0 === null) t0 = now;
    const t = reduce ? END : (now - t0) / 1000;
    camera(t);
    ctx.clearRect(0, 0, W, H); ctx.lineWidth = 1; ctx.lineCap = 'round';
    for (let r = 0; r < NR; r++) line(0, r * STEP, PW, r * STEP, t);
    for (let c = 0; c < NC; c++) line(c * STEP, 0, c * STEP, PH, t);
    for (let r = 0; r < NR; r++) for (let c = 0; c < NC; c++) cross(c * STEP, r * STEP, t);
    ctx.globalAlpha = 1;
    if (t < END) requestAnimationFrame(frame); else if (!done) {{ done = true; bye(); }}
  }}
  const go = () => {{ document.body.classList.add('go'); requestAnimationFrame(frame); }};
  (document.fonts && document.fonts.ready ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 1500))]) : Promise.resolve()).then(go);
}})();
</script></body></html>"""



def footer_html(marge: str = "40px") -> str:
    """Pied de page : bande « zone restreinte » hachurée rouge, dans le flux (ne recouvre jamais les modules)."""
    return (
        f'<footer style="position:relative;margin-top:{marge};height:73px;border-top:3px solid {RED}">'
        f'<div aria-hidden="true" style="position:absolute;inset:0;background-image:{HATCH_BOLD};opacity:.8;'
        f'clip-path:polygon(0 0,100% 0,100% 100%,0 100%)"></div>'
        f'<div aria-hidden="true" style="position:absolute;left:0;top:-19px;width:220px;height:19px;background-image:{HATCH_BOLD};opacity:.8;'
        f'clip-path:polygon(0 0,40% 0,40% 50%,75% 50%,75% 100%,0 100%)"></div>'
        f'<div style="position:absolute;left:24px;top:50%;transform:translateY(-50%);display:flex;align-items:center;gap:14px;'
        f'padding:5px 16px;background:{SF};border:2px solid {RED}">'
        f'{chevrons(22, TX, AC)}'
        f'<span style="font-family:{FH};font-size:14px;font-weight:700;letter-spacing:.18em;color:#FFFFFF">SONDE · ZONE RESTREINTE</span>'
        f'<span style="width:1px;height:20px;background:{RED}"></span>'
        f'<span style="font-family:{FB};font-size:14px;font-weight:700;letter-spacing:.2em;color:{WA}">LECTURE SEULE · AUCUNE ÉCRITURE DANS MERCATOR</span></div>'
        f'</footer>'
    )


# --------------------------------------------------------------------------- accès (écran de connexion)

# --------------------------------------------------------------------------- comptes et droits (base locale sonde.db)
# Les comptes vivent dans sonde.db (table comptes) : identifiant, empreinte PBKDF2 du mot de passe, rôle, droits, état.
# Au premier lancement, les comptes de secrets.toml sont repris comme ADMIN et un compte « admin » est créé
# (mot de passe provisoire affiché une seule fois dans la fenêtre de lancement, à changer à la première connexion).
ITER_MDP = 200_000
ONGLETS_DROITS = [("sessions", "SESSIONS"), ("documents", "DOCUMENTS"), ("utilisateurs", "UTILISATEURS"),
                  ("alertes", "ALERTES"), ("base", "BASE DE DONNÉES"), ("auditing", "AUDITING")]
ACTIONS_DROITS = [("disposition", "Modifier la disposition des modules"), ("traiter", "Traiter les alertes (VUE / OK)"),
                  ("reglages", "Régler les types d’alertes"), ("export", "Exporter en CSV"), ("sql", "Voir les requêtes SQL")]
DROITS_DEFAUT = {"onglets": {c: c != "auditing" for c, _ in ONGLETS_DROITS},
                 "actions": {"disposition": True, "traiter": True, "reglages": False, "export": True, "sql": False}}
DROITS_ADMIN = {"onglets": {c: True for c, _ in ONGLETS_DROITS}, "actions": {c: True for c, _ in ACTIONS_DROITS}}


def empreinte_mdp(mdp: str) -> str:
    sel = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"), sel, ITER_MDP)
    return f"pbkdf2_sha256${ITER_MDP}${sel.hex()}${h.hex()}"


def mdp_provisoire() -> str:
    import secrets as _s
    alpha = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(_s.choice(alpha) for _ in range(12))


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def journal_compte(par: str, ident: str, action: str):
    with _verrou_base, _base() as cx:
        cx.execute("INSERT INTO journal_comptes (moment, par, ident, action) VALUES (?, ?, ?, ?)", (_maintenant(), par, ident, action))


def _init_comptes():
    with _verrou_base, _base() as cx:
        cx.executescript("""
            CREATE TABLE IF NOT EXISTS comptes (ident TEXT PRIMARY KEY, empreinte TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'utilisateur',
                droits TEXT NOT NULL DEFAULT '{}', actif INTEGER NOT NULL DEFAULT 1, changer_mdp INTEGER NOT NULL DEFAULT 0,
                cree_le TEXT, cree_par TEXT, modifie_le TEXT, dernier_acces TEXT);
            CREATE TABLE IF NOT EXISTS journal_comptes (id INTEGER PRIMARY KEY AUTOINCREMENT, moment TEXT NOT NULL, par TEXT NOT NULL,
                ident TEXT NOT NULL, action TEXT NOT NULL);
        """)
        if DEMO:                         # démo : compte administrateur « demo », mot de passe « demo », toujours présent et actif
            m = _maintenant()
            cx.execute("DELETE FROM comptes WHERE ident = 'démo'")
            cx.execute("INSERT OR IGNORE INTO comptes VALUES ('demo', ?, 'admin', ?, 1, 0, ?, 'démo', ?, NULL)",
                       (empreinte_mdp("demo"), json.dumps(DROITS_ADMIN), m, m))
            cx.execute("UPDATE comptes SET role = 'admin', actif = 1, changer_mdp = 0 WHERE ident = 'demo'")
            return
        if cx.execute("SELECT 1 FROM comptes LIMIT 1").fetchone():
            return
        m = _maintenant()
        if (CONFIG or {}).get("source") != "secrets":
            return                       # installation : le compte administrateur est créé par l'assistant
        try:
            anciens = {str(k).strip().lower(): str(v) for k, v in dict(st.secrets["acces"]["utilisateurs"]).items()}
        except Exception:
            anciens = {}
        for ident, emp in anciens.items():
            cx.execute("INSERT OR IGNORE INTO comptes VALUES (?, ?, 'admin', ?, 1, 0, ?, 'secrets.toml', ?, NULL)",
                       (ident, emp, json.dumps(DROITS_ADMIN), m, m))
        if "admin" not in anciens:
            mdp = mdp_provisoire()
            cx.execute("INSERT INTO comptes VALUES ('admin', ?, 'admin', ?, 1, 1, ?, 'installation', ?, NULL)",
                       (empreinte_mdp(mdp), json.dumps(DROITS_ADMIN), m, m))
            print("\n" + "=" * 64 + "\n SONDE · compte ADMIN créé\n identifiant : admin\n mot de passe provisoire : " + mdp
                  + "\n (à changer à la première connexion)\n" + "=" * 64 + "\n", flush=True)
        cx.execute("INSERT INTO journal_comptes (moment, par, ident, action) VALUES (?, 'installation', '*', ?)",
                   (m, f"reprise de {len(anciens)} compte(s) de secrets.toml"))


_init_comptes()


def lire_comptes() -> list[dict]:
    with _verrou_base, _base() as cx:
        cx.row_factory = sqlite3.Row
        return [dict(r) for r in cx.execute("SELECT * FROM comptes ORDER BY role, ident").fetchall()]


def compte(ident: str) -> dict | None:
    with _verrou_base, _base() as cx:
        cx.row_factory = sqlite3.Row
        r = cx.execute("SELECT * FROM comptes WHERE ident = ?", (str(ident or "").strip().lower(),)).fetchone()
    return dict(r) if r else None


def comptes() -> dict:
    """Comptes actifs : identifiant = empreinte PBKDF2 (sert à la connexion et à la signature des sessions)."""
    try:
        with _verrou_base, _base() as cx:
            return {i: e for i, e in cx.execute("SELECT ident, empreinte FROM comptes WHERE actif = 1").fetchall()}
    except Exception:
        return {}


def droits(ident: str) -> dict:
    c = compte(ident)
    if not c:
        return {"admin": False, "onglets": {}, "actions": {}}
    if c["role"] == "admin":
        return {"admin": True, **json.loads(json.dumps(DROITS_ADMIN))}
    try:
        d = json.loads(c["droits"] or "{}")
    except Exception:
        d = {}
    return {"admin": False,
            "onglets": {k: bool(d.get("onglets", {}).get(k, DROITS_DEFAUT["onglets"][k])) for k, _ in ONGLETS_DROITS},
            "actions": {k: bool(d.get("actions", {}).get(k, DROITS_DEFAUT["actions"][k])) for k, _ in ACTIONS_DROITS}}


def verifier(ident: str, mdp: str) -> bool:
    if DEMO and ident.strip().lower() == "demo" and mdp == "demo":
        return True                      # démo : demo / demo fonctionne toujours, même si un visiteur a changé le mot de passe
    ref = comptes().get(ident.strip().lower(), "pbkdf2_sha256$200000$00$00")
    try:
        algo, it, sel, h = ref.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"), bytes.fromhex(sel), int(it)).hex()
    except Exception:
        return False
    return algo == "pbkdf2_sha256" and ident.strip().lower() in comptes() and hmac.compare_digest(calc, h)


def maj_compte(ident: str, par: str, action: str, **champs):
    champs["modifie_le"] = _maintenant()
    with _verrou_base, _base() as cx:
        cx.execute(f"UPDATE comptes SET {', '.join(k + ' = ?' for k in champs)} WHERE ident = ?", (*champs.values(), ident))
        cx.execute("INSERT INTO journal_comptes (moment, par, ident, action) VALUES (?, ?, ?, ?)", (_maintenant(), par, ident, action))


def n_admins_actifs(sauf: str = "") -> int:
    with _verrou_base, _base() as cx:
        return cx.execute("SELECT COUNT(*) FROM comptes WHERE role = 'admin' AND actif = 1 AND ident <> ?", (sauf,)).fetchone()[0]


# --- session mémorisée dans le navigateur : un rafraîchissement de la page ne redemande pas la connexion
COOKIE, DUREE_SESSION = "sonde_session", 12 * 3600       # 12 h


def _cle_session() -> bytes:
    """Clé secrète locale (fichier .sonde_cle à côté de l'application), créée au premier lancement."""
    f = SC.DONNEES / ".sonde_cle"
    try:
        return bytes.fromhex(f.read_text().strip())
    except Exception:
        cle = os.urandom(32)
        f.write_text(cle.hex())
        return cle


def _signature(user: str, exp: int) -> str:
    # l'empreinte du mot de passe entre dans la signature : changer le mot de passe invalide les sessions ouvertes
    return hmac.new(_cle_session(), f"{user}|{exp}|{comptes().get(user, '')}".encode("utf-8"), hashlib.sha256).hexdigest()


def jeton_session(user: str) -> str:
    exp = int(time.time()) + DUREE_SESSION
    return f"{quote_plus(user)}.{exp}.{_signature(user, exp)}"


def lire_jeton(val: str | None) -> str | None:
    try:
        u, exp, sig = str(val or "").split(".")
        user, exp = unquote_plus(u), int(exp)
    except ValueError:
        return None
    if exp < time.time() or user not in comptes() or not hmac.compare_digest(sig, _signature(user, exp)):
        return None
    return user


def cookie_js(valeur: str, max_age: int) -> str:
    """Petit script (iframe invisible, même origine) qui pose ou efface le cookie de session dans la page."""
    return (f'<script>window.parent.document.cookie = "{COOKIE}={valeur}; path=/; max-age={max_age}; SameSite=Strict";</script>')


def ecran_connexion():
    """Écran d'identification : module ardoise centré, même grammaire que les panneaux de la page."""
    def show_l(markup: str):   # éléments de l'écran de connexion, repérés par la classe lgx
        show('<div class="lgx">' + markup + '</div>')
    # écran sobre (proposition 05) : bandeau ardoise avec le logo, carte claire centrée à liseré cuivre, pied de page discret
    intro = not st.session_state.get("login_anime", False)
    # carte sombre qui flotte doucement (après une courte apparition au premier affichage)
    off = ANIM.get("offset", 0)   # 6,1 s quand l'écran de démarrage vient d'être lancé : la carte apparaît après lui
    apparait = (f"animation:lgin .45s cubic-bezier(.2,.7,.2,1) {off:.2f}s both, lgflotte 4s ease-in-out {off + .45:.2f}s infinite;" if intro
                else "animation:lgflotte 4s ease-in-out infinite;")
    # thème Workspace : carte blanche, donc logo QITO assombri (il n'existe qu'en version claire)
    _qito_css = 'img[alt="QITO"] { filter:invert(1) hue-rotate(180deg) brightness(.85); }' if THEME_UI == "WORKSPACE" else ""
    show(f"""<style>
@keyframes lgin {{ from {{ opacity:0; transform:translateY(8px); }} to {{ opacity:1; transform:none; }} }}
@keyframes lgout {{ to {{ opacity:0; }} }}
@keyframes lgflotte {{ 0%, 100% {{ transform:translateY(0); box-shadow:0 14px 30px rgba(15,20,26,.32); }}
  50% {{ transform:translateY(-12px); box-shadow:0 30px 48px rgba(15,20,26,.20); }} }}
[data-testid="stHeader"] {{ background:transparent !important; }}
[data-testid="stForm"] {{ background:{SF} !important; border:0 !important; border-top:3px solid {AC} !important; border-radius:0 !important;
  padding:26px 28px 24px !important; box-shadow:0 14px 30px rgba(15,20,26,.30); {apparait} }}
[data-testid="stForm"] label p {{ font-family:{FB} !important; font-size:14px !important; font-weight:700 !important; letter-spacing:0; color:{MU} !important; text-transform:none; }}
[data-testid="stForm"] [data-baseweb="input"], [data-testid="stForm"] [data-baseweb="base-input"],
[data-testid="stForm"] [data-testid="stTextInputRootElement"] {{ background:#273140 !important; border-radius:6px !important; border-color:{LN} !important; }}
[data-testid="stForm"] [data-testid="stTextInputRootElement"]:focus-within, [data-testid="stForm"] [data-baseweb="input"]:focus-within {{ border-color:{AC} !important; }}
[data-testid="stForm"] input {{ background:#273140 !important; color:{TX} !important; caret-color:{AC}; font-family:{FB}; font-size:17px; font-weight:600; }}
[data-testid="stForm"] [data-testid="stTextInputRootElement"] *:not(input) {{ background:#273140 !important; color:{MU} !important; }}
[data-testid="stForm"] [data-testid="InputInstructions"] {{ display:none; }}
[data-testid="stForm"] [role="radiogroup"] {{ gap:18px; }}
{_qito_css}
[data-testid="stForm"] [role="radiogroup"] label p {{ font-family:{FB} !important; font-size:15px !important; font-weight:600 !important; color:{TX} !important; }}
.st-key-lg_carte {{ width:min(380px, 92vw) !important; margin:0 auto !important; }}
.st-key-lg_chg_btn {{ display:flex; justify-content:center; margin-top:-4px; }}
.st-key-lg_chg_btn button {{ background:none !important; border:0 !important; min-height:0 !important; padding:2px 6px !important; }}
.st-key-lg_chg_btn button p {{ font-family:{FB} !important; font-size:13.5px !important; font-weight:600 !important; color:#5A6573 !important;
  letter-spacing:0 !important; text-transform:none !important; text-decoration:underline; text-underline-offset:3px; }}
.st-key-lg_chg_btn button:hover p {{ color:{AC} !important; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-lg_carte) {{ width:100%; display:flex; justify-content:center; }}
/* champs remplis automatiquement par le navigateur : garder le fond sombre au lieu du bleu clair */
[data-testid="stForm"] input:-webkit-autofill, [data-testid="stForm"] input:-webkit-autofill:hover, [data-testid="stForm"] input:-webkit-autofill:focus {{
  -webkit-box-shadow:0 0 0 100px #273140 inset !important; -webkit-text-fill-color:{TX} !important; caret-color:{AC}; transition:background-color 9999s; }}
[data-testid="stForm"] [data-testid="stElementContainer"]:has([data-testid="stFormSubmitButton"]), [data-testid="stFormSubmitButton"] {{ width:100% !important; }}
[data-testid="stFormSubmitButton"] button {{ width:100%; min-height:46px; margin-top:6px; border-radius:6px; background:{AC}; color:#FFFFFF; border:1px solid {AC}; }}
[data-testid="stFormSubmitButton"] button p {{ color:#FFFFFF !important; font-family:{FB} !important; font-size:16px !important; font-weight:700; letter-spacing:.04em; }}
[data-testid="stFormSubmitButton"] button:hover {{ background:#C9742F; border-color:#C9742F; color:#FFFFFF; }}
.lg-pied {{ position:fixed; left:0; right:0; bottom:22px; text-align:center; font-family:{FB}; font-size:14px; font-weight:600; color:{HM}; }}
</style>""")
    mid = st.container(key="lg_carte")   # carte centrée, largeur fixe
    with mid:
        show_l('<div style="height:calc(50vh - 206px)"></div>')
        bloque = st.session_state.get("bloque_jusqu", 0) - time.time()
        with st.form("connexion", clear_on_submit=False, border=False):
            show_l(f'<div style="display:flex;flex-direction:column;align-items:center;gap:8px;margin:2px 0 6px">{logo_sonde_clair(46)}'
                   f'<span style="font-family:{FH};font-size:22px;font-weight:700;letter-spacing:.18em;color:{TX};line-height:1">SONDE '
                   f'</span><span style="display:inline-flex;align-items:center;gap:7px;margin-top:-2px"><span style="font-family:{FB};font-size:13px;font-weight:600;color:{MU}">by</span><img src="{QITO_CLAIR}" alt="QITO" style="height:15px;width:auto"></span>'
                   f'<span style="font-family:{FB};font-size:15px;font-weight:600;color:{MU};margin-top:4px">Identification</span></div>')
            ident = st.text_input("Identifiant", value="demo" if DEMO else "", autocomplete="username")
            chg = st.session_state.get("lg_chg", False) and not DEMO
            mdp = st.text_input("Mot de passe actuel" if chg else "Mot de passe", value="demo" if DEMO else "", type="password",
                                autocomplete="current-password")
            if chg:
                n1 = st.text_input("Nouveau mot de passe (8 caractères minimum)", type="password", autocomplete="new-password")
                n2 = st.text_input("Confirmer le nouveau mot de passe", type="password", autocomplete="new-password")
            theme_choisi = st.radio("Thème", list(THEMES_UI), index=list(THEMES_UI).index(THEME_UI), horizontal=True,
                                    format_func=lambda t: THEMES_UI[t], key="lg_theme")
            ok = st.form_submit_button("Changer et se connecter" if chg else "Se connecter")
        if DEMO:
            show_l(f'<div style="text-align:center;font-family:{FB};font-size:14px;font-weight:600;color:{MU};margin-top:6px">'
                   f'Version de démonstration · identifiant <b style="color:{AC}">demo</b> · mot de passe <b style="color:{AC}">demo</b></div>')
        else:
            st.button("Annuler le changement de mot de passe" if chg else "Changer mon mot de passe", key="lg_chg_btn", type="tertiary",
                      on_click=lambda: st.session_state.update(lg_chg=not st.session_state.get("lg_chg", False)))
        msg = ""
        if ok:
            if bloque > 0:
                msg = f"TROP DE TENTATIVES · RÉESSAYEZ DANS {math.ceil(bloque)} S"
            elif chg and verifier(ident, mdp) and (len(n1) < 8 or n1 != n2 or n1 == mdp):
                msg = ("NOUVEAU MOT DE PASSE TROP COURT · 8 CARACTÈRES MINIMUM" if len(n1) < 8 else
                       "LES DEUX SAISIES DU NOUVEAU MOT DE PASSE NE CORRESPONDENT PAS" if n1 != n2 else
                       "LE NOUVEAU MOT DE PASSE DOIT ÊTRE DIFFÉRENT DE L’ACTUEL")
            elif verifier(ident, mdp):
                if chg:
                    i = ident.strip().lower()
                    maj_compte(i, i, "mot de passe changé (écran de connexion)", empreinte=empreinte_mdp(n1), changer_mdp=0)
                    st.session_state["lg_chg"] = False
                st.session_state["utilisateur"] = ident.strip().lower()
                st.session_state["theme_ui"] = theme_choisi              # thème choisi : appliqué tout de suite et retenu pour ce compte
                ecrire_theme(ident.strip().lower(), theme_choisi)
                with _verrou_base, _base() as cx:
                    cx.execute("UPDATE comptes SET dernier_acces = ? WHERE ident = ?", (_maintenant(), ident.strip().lower()))
                st.session_state.pop("echecs", None)
                st.session_state["intro_jouee"] = False
                st.session_state["vient_de_se_connecter"] = True
                st.session_state["poser_cookie"] = True
                # sortie : les crochets repartent vers les coins de l'écran, le module s'efface, puis la page se construit
                show_l(f'<div role="status" style="text-align:center;margin-top:12px;font-family:{FB};font-size:15px;font-weight:700;color:{HA}">'
                       f'Accès autorisé</div>')
                show('<style>[data-testid="stForm"] { animation:lgout .3s ease-in forwards !important; }</style>')
                time.sleep(.4)
                st.rerun()
            else:
                n = st.session_state.get("echecs", 0) + 1
                st.session_state["echecs"] = n
                if n >= 5:
                    st.session_state["bloque_jusqu"] = time.time() + 30
                    st.session_state["echecs"] = 0
                    msg = "ACCÈS REFUSÉ · 5 ÉCHECS · VERROUILLÉ 30 S"
                else:
                    msg = "ACCÈS REFUSÉ · IDENTIFIANT OU MOT DE PASSE INCORRECT"
        if msg:
            show_l(f'<div role="alert" style="margin-top:12px;padding:11px 14px;background:#FDECEC;border-left:3px solid {RED};'
                   f'font-family:{FB};font-size:15px;font-weight:700;color:{RED}">{msg.capitalize()}</div>')
        show_l(f'<div class="lg-pied">SONDE by QITO · v{SC.VERSION}' + (f' · {e(CONFIG.get("client", ""))}' if CONFIG.get('client') else '') + ' · base Mercator · lecture seule</div>')
        st.session_state["login_anime"] = True
        if not comptes():
            show_l(f'<div style="margin-top:14px">' + panel(
                f'{head("00", "AUCUN COMPTE", "ACCÈS")}'
                f'<p style="margin:8px 0 0;font-family:{FB};font-size:16px;color:{TX}">Aucun compte actif. '
                f'Demandez à un administrateur de SONDE de réactiver votre compte.</p>',
                delay=.7, alert=True) + '</div>')


# --------------------------------------------------------------------------- style global

# juste après la connexion : les éléments de l'écran de connexion (classe lgx) encore à l'écran, marqués « stale »
# par Streamlit pendant que la page se calcule, sont masqués ; sinon on voit l'écran de connexion et la page en même temps.
# conteneur toujours présent en tête de page : l'écran de démarrage et ce style y sont placés quand il le faut, sans
# décaler les éléments suivants (sinon Streamlit garde affichés en double les éléments du passage précédent).
entete = st.container(key="entete")
if st.session_state.pop("vient_de_se_connecter", False):
    with entete:
        show('<style>[data-stale="true"]:has(.lgx) { display:none !important; }</style>')

show(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Michroma&family=Rajdhani:wght@500;600;700&family=Roboto:wght@400;500;700&display=swap');
/* curseur de souris (proposition 8) : triangle cuivre incliné, liseré ardoise ; les liens et boutons gardent leur main */
html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"] {{ cursor:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIyMiIgaGVpZ2h0PSIyMiI+PHBhdGggZD0iTTIgMiBMMjAgOSBMMTEgMTEgTDkgMjAgWiIgZmlsbD0iI0UwOEE0QSIgc3Ryb2tlPSIjMUYyNzMwIiBzdHJva2Utd2lkdGg9IjEuMiIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPjwvc3ZnPg==") 2 2, auto; }}
/* conteneur de tête (écran de démarrage, cookie) : hors du flux de la page, qu'il soit rempli ou vide.
   Sinon il ajoutait 32 px au-dessus des onglets au premier affichage puis disparaissait aux rafraîchissements :
   les modules remontaient alors sous la barre d'onglets. Les 32 px sont désormais fixes (marge du haut). */
.st-key-entete, :has(> .st-key-entete) {{ position:absolute !important; top:0; left:0; width:0 !important; height:0 !important; overflow:visible; }}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {{ padding-top:32px; }}
/* onglets : un style seul ou le bouton flottant des réglages d'alertes ne doivent pas décaler les modules
   (sinon l'onglet ALERTES commençait 32 px plus bas que les autres) */
[data-testid="stTabPanel"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style:only-child) {{ display:none !important; }}
[data-testid="stTabPanel"] > [data-testid="stVerticalBlock"] > :has(> .st-key-pop_al) {{ position:absolute !important; width:0 !important; height:0 !important; }}
[data-testid="stAppViewContainer"], [data-testid="stApp"] {{ background-color:{BG}; }}
/* quadrillage du plan sur un calque à part : net au centre, de plus en plus transparent vers les bords de la page */
[data-testid="stAppViewContainer"]::before {{
  content:""; position:fixed; inset:0; z-index:0; pointer-events:none;
  background-image:url("{PLAN_TILE}"); background-size:160px 160px; background-position:center top;
  -webkit-mask-image:linear-gradient(90deg,transparent 0%,rgba(0,0,0,.25) 10%,#000 30%,#000 70%,rgba(0,0,0,.25) 90%,transparent 100%);
          mask-image:linear-gradient(90deg,transparent 0%,rgba(0,0,0,.25) 10%,#000 30%,#000 70%,rgba(0,0,0,.25) 90%,transparent 100%);
}}
[data-testid="stAppViewContainer"] > * {{ position:relative; z-index:1; }}
[data-testid="stHeader"] {{ background:transparent; }}
[data-testid="stHeaderActionElements"], [data-testid="stMarkdownContainer"] h1 a, [data-testid="stMarkdownContainer"] h2 a {{ display:none !important; }}
[data-testid="stMarkdownContainer"] h1, [data-testid="stMarkdownContainer"] h2 {{ padding:0 !important; }}
/* la page occupe toute la largeur de l'écran (marges proportionnelles) : les modules s'élargissent avec l'écran */
.block-container {{ padding-top:.6rem; max-width:none; padding-left:clamp(16px, 3vw, 64px) !important; padding-right:clamp(16px, 3vw, 64px) !important; }}
[data-testid="stMarkdownContainer"], label, .stCaption, [data-testid="stCaptionContainer"] {{ color:{HM} !important; font-family:{FB}; }}
/* ---- haut de page « bandeau ardoise » : en-tête et onglets sur une bande sombre pleine largeur */
.sd-hdr {{ position:relative; }}
.sd-hdr::before {{ content:""; position:absolute; left:50%; width:100vw; transform:translateX(-50%); top:-400px; bottom:-68px;
  background:{BSF}; z-index:-1; pointer-events:none; }}
[data-testid="stHeader"] button, [data-testid="stHeader"] a, [data-testid="stHeader"] span {{ color:{MU} !important; }}
/* la barre du haut (logo, nom, onglets, bouton DISPOSITION) reste visible quand on fait défiler : chaque morceau est « collé »
   à sa place d'origine et les modules passent en dessous */
/* barre Streamlit du haut (menu, « Rerun »…) retirée, et l'espace au-dessus de l'en-tête supprimé */
[data-testid="stHeader"] {{ display:none !important; }}
[data-testid="stMainBlockContainer"] {{ padding-top:0 !important; margin-top:-32px; }}
[data-testid="stElementContainer"]:has(.sd-hdr) {{ position:sticky; top:32px; z-index:60; }}
/* téléphone : en-tête sur une seule ligne — logo et nom réduits, sous-titre masqué, carte opérateur réduite à l'avatar */
@media (max-width:640px) {{
  .sd-hdr header {{ gap:10px !important; flex-wrap:nowrap; }}
  .sd-hdr header > svg {{ width:36px; height:36px; }}
  .sd-hdr header > div:nth-child(2) {{ flex:none; }}
  .sd-hdr header h1 {{ font-size:21px !important; letter-spacing:.1em !important; white-space:nowrap; }}
  .sd-hdr header h1 img {{ height:15px !important; }}
  .sd-hdr header h1 > span > span > span {{ font-size:11px !important; }}
  .sd-hdr header p {{ display:none; }}
  .sd-op {{ gap:0 !important; }}
  .sd-op > div:nth-child(2), .sd-op > div:last-child {{ display:none !important; }}
  .sd-op > div:first-child {{ width:32px !important; height:32px !important; font-size:15px !important; }}
  .sd-hdr header > div.sd-op {{ margin-right:84px !important; }}
}}
@media (max-width:460px) {{ .sd-hdr header h1 > span > span {{ display:none !important; }} }}   /* « by QITO » masqué sur les petits téléphones */
[data-testid="stTabs"] [role="tablist"] {{ position:sticky !important; top:152px; z-index:61; background:{BSF} !important;
  box-shadow:0 0 0 100vmax {BSF}; clip-path:inset(0 -100vmax 0 -100vmax); }}
[data-testid="stTabs"] [role="tablist"] {{
  gap:30px !important; background:transparent; overflow-x:auto; overflow-y:visible; padding-right:180px;
}}
[data-testid="stTabs"] [role="tab"] {{
  flex:none; min-height:36px; height:36px; margin:0 !important; padding:0 0 4px !important; background:transparent; border:0 !important;
}}
[data-testid="stTabs"] [role="tab"] p {{
  font-family:'Rajdhani',sans-serif !important; font-size:16px !important; font-weight:700 !important; letter-spacing:.08em; color:{BMU} !important; white-space:nowrap;
}}
[data-testid="stTabs"] [role="tab"]:hover p {{ color:{BTX} !important; }}
/* ligne orange de l'onglet (6 px) : une seule ligne qui glisse vers l'onglet survolé puis revient sur l'onglet actif
   (proposition 1 ; posée par le composant de disposition). Repli sans script : soulignement fixe sur l'onglet actif */
[data-testid="stTabs"] [role="tablist"] {{ position:relative; }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{ box-shadow:inset 0 -6px 0 {AC}; }}
html.sd-ul-ok [data-testid="stTabs"] [role="tab"][aria-selected="true"] {{ box-shadow:none; }}
/* déplacement par transform (calculé par la carte graphique) : fluide même quand la page travaille */
.sd-ul {{ position:absolute; bottom:0; left:0; height:6px; width:100px; background:{AC}; pointer-events:none; z-index:2;
  transform-origin:0 0; transform:translateX(0) scaleX(0); will-change:transform;
  transition:transform .32s cubic-bezier(.2,.7,.2,1); }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{ color:{BTX} !important; }}
[data-testid="stTabs"] [role="tab"]:focus-visible {{ outline:2px solid {AC}; outline-offset:2px; }}
[data-baseweb="tab-highlight"] {{ display:none !important; }}
[data-testid="stDataFrame"] {{ background:{TABLE_BG}; border:1px solid {RL}; padding:6px; }}
.stButton button, .stDownloadButton button {{
  font-family:{FH}; font-size:12px; letter-spacing:.14em; border-radius:0; min-height:44px;
  background:{SF}; color:{AC}; border:1px solid {LN};
}}
.stButton button:hover, .stDownloadButton button:hover {{ background:{AC}; color:#FFFFFF; border-color:{AC}; }}
.stButton button [data-testid="stMarkdownContainer"], .stDownloadButton button [data-testid="stMarkdownContainer"],
.stButton button p, .stDownloadButton button p {{ color:inherit !important; font-family:{FH} !important; font-size:12px !important; letter-spacing:.14em; }}
[data-testid="stSidebar"] {{ background:#E4E6E9; }}
/* ---- grille des modules de la vue d'ensemble (12 colonnes, ordre propre à chaque utilisateur) */
/* grille en cases : 12 colonnes × rangées de 40 px (+16 px d'écart) ; les petits modules comblent les trous (empilement) */
.sd-grid {{ display:grid; grid-template-columns:repeat(12, minmax(0, 1fr)); grid-auto-rows:40px; grid-auto-flow:row dense; gap:16px; margin:20px 0 16px; }}
.sd-mod {{ grid-column:span var(--span, 12); grid-row:span var(--rspan, var(--est, 3)); position:relative; display:flex; flex-direction:column;
  min-width:0; min-height:0; container-type:inline-size; }}
.sd-mod:not([data-rows="0"]) {{ grid-row:span var(--rows); }}
/* place libre choisie par glisser-déposer : colonne / rangée de départ */
.sd-mod[data-c] {{ grid-column:var(--c) / span var(--span, 12); grid-row:var(--r) / span var(--rspan, var(--est, 3)); }}
.sd-mod[data-c]:not([data-rows="0"]) {{ grid-row:var(--r) / span var(--rows); }}
.sd-grid.sd-edit {{ padding-bottom:112px; }}
.sd-mod > div:first-child {{ flex:1; min-height:0; overflow:hidden; }}
/* vue réduite : chiffre clé + titre, à la place du contenu quand le module est trop petit */
.sd-sum {{ display:none; position:absolute; inset:0; z-index:2; flex-direction:column; align-items:center; justify-content:center;
  gap:4px; padding:6px 10px; background:var(--m-bg, {SF}); border:none; border-top:2px solid var(--m-ac, {AC}); overflow:hidden; text-align:center; }}
.sd-sum-l {{ font-family:{FB}; font-size:clamp(9px, 5cqi, 13px); font-weight:700; letter-spacing:.16em; color:var(--m-mu, {MU}); white-space:nowrap;
  max-width:100%; overflow:hidden; text-overflow:ellipsis; }}
.sd-sum-l b {{ color:var(--m-ac, {AC}); font-weight:700; }}
.sd-sum-n {{ font-family:{FH}; font-size:max(16px, min(24cqi, calc(var(--mh, 96px) * .5), 120px)); line-height:1; color:var(--m-tx, {TX}); white-space:nowrap; }}
.sd-sum-s {{ font-family:{FB}; font-size:clamp(9px, 5cqi, 13px); font-weight:700; letter-spacing:.1em; color:var(--m-wa, {WA}); }}
/* listes qui défilent dans leur module : rail fin à hachures, curseur cuivre biseauté */
/* module 14 · suivi des alertes */
.sd-al-cols {{ display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }}
.sd-al-h {{ display:flex; justify-content:space-between; padding-bottom:5px; border-bottom:2px solid; font-family:{FH}; font-size:11px;
  letter-spacing:.14em; color:var(--m-tx, {TX}); }}
.sd-al-h span:last-child {{ color:var(--m-mu, {MU}); }}
.sd-al-c {{ display:flex; margin-top:7px; background:rgba(255,255,255,.05); border-left:3px solid; min-height:72px; }}
.sd-al-t {{ flex:1; min-width:0; padding:8px 10px; display:flex; flex-direction:column; gap:2px; }}
.sd-al-t b {{ font-family:{FB}; font-size:14px; font-weight:700; color:var(--m-tx, {TX}); line-height:1.2; }}
.sd-al-t > span {{ font-family:{FB}; font-size:12px; color:var(--m-mu, {MU}); }}
.sd-al-bande {{ width:54px; flex:none; display:flex; flex-direction:column; }}
.sd-al-b {{ flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:2px; cursor:pointer; user-select:none;
  background:#273140; border-left:1px solid {LN}; font-family:{FB}; font-size:8.5px; font-weight:700; letter-spacing:.12em; color:{MU};
  transition:filter .15s; }}
.sd-al-b + .sd-al-b {{ border-top:1px solid {LN}; }}
.sd-al-b i {{ font-style:normal; font-size:12px; line-height:1; color:{TX}; }}
.sd-al-b.sd-al-ok {{ background:{AC}; color:#FFFFFF; }}
.sd-al-b.sd-al-ok i {{ color:#FFFFFF; }}
.sd-al-b:hover, .sd-al-b:focus-visible {{ filter:brightness(1.15); outline:none; }}
.sd-al-b.sd-al-envoi {{ opacity:.5; pointer-events:none; }}
.sd-edit .sd-al-b {{ pointer-events:none; }}
.sd-al-vide {{ padding:10px 2px; font-family:{FB}; font-size:13px; color:var(--m-mu, {MU}); }}
.sd-scroll {{ flex:1 1 auto; min-height:0; overflow-y:auto; overflow-x:hidden; margin-right:-12px; padding-right:12px; overscroll-behavior:contain; }}
/* fondu en bas (et en haut) tant qu'il reste du contenu à faire défiler : classes posées par le composant de disposition */
.sd-scroll.sd-plus-bas {{ -webkit-mask-image:linear-gradient(#000 calc(100% - 56px), transparent); mask-image:linear-gradient(#000 calc(100% - 56px), transparent); }}
.sd-scroll.sd-plus-haut {{ -webkit-mask-image:linear-gradient(transparent, #000 40px); mask-image:linear-gradient(transparent, #000 40px); }}
.sd-scroll.sd-plus-haut.sd-plus-bas {{ -webkit-mask-image:linear-gradient(transparent, #000 40px, #000 calc(100% - 56px), transparent);
  mask-image:linear-gradient(transparent, #000 40px, #000 calc(100% - 56px), transparent); }}
.sd-scroll::-webkit-scrollbar {{ width:8px; }}
.sd-scroll::-webkit-scrollbar-track {{ background:repeating-linear-gradient(135deg, var(--m-ln, {LN}) 0 1px, transparent 1px 5px);
  border-left:1px solid var(--m-ln, {LN}); }}
.sd-scroll::-webkit-scrollbar-thumb {{ background:var(--m-ac, {AC}); min-height:36px;
  clip-path:polygon(0 4px, 4px 0, 100% 0, 100% calc(100% - 4px), calc(100% - 4px) 100%, 0 100%); }}
.sd-scroll::-webkit-scrollbar-thumb:hover {{ background:var(--m-tx, {TX}); }}
.sd-scroll::-webkit-scrollbar-button {{ display:none; }}
@supports not selector(::-webkit-scrollbar) {{ .sd-scroll {{ scrollbar-width:thin; scrollbar-color:var(--m-ac, {AC}) transparent; }} }}
html.sd-mesure .sd-scroll {{ overflow:visible !important; flex:none !important; }}
/* info-bulle immédiate (nom du PC au survol de l'icône) : boîte posée par le composant au-dessus de toute la page,
   toujours entièrement visible (elle n'est pas coupée par le module ni par la liste qui défile) */
#sd-tipbox {{ position:fixed; z-index:100000; padding:5px 10px; font-family:{FH}; font-size:11px; font-weight:700; letter-spacing:.1em;
  white-space:nowrap; pointer-events:none; clip-path:polygon(6px 0,100% 0,100% 100%,0 100%,0 6px); }}
.sd-tip:hover {{ border-color:var(--m-ac, {AC}) !important; }}
/* chiffres clés (modules 01-03) : mis à l'échelle de la place du module par le composant (zoom écrit dans #sd-auto) */
.sd-kpi {{ width:fit-content; max-width:100%; margin:auto 0; }}
html.sd-mesure .sd-kpi {{ zoom:1 !important; }}
html.sd-mesure .sd-mod > div:first-child {{ flex:none !important; height:auto !important; max-height:none !important; }}
html.sd-mesure .sd-mod > .sd-sum {{ display:none !important; }}
.sd-sum-a .sd-sum-n {{ color:var(--m-wa, {WA}); }}
.sd-sum-a::before {{ content:""; position:absolute; left:0; right:0; top:0; height:5px; background-image:{HATCH}; }}
.sd-eye {{ position:absolute; top:-12px; right:14px; z-index:6; width:28px; height:22px; padding:0; display:flex; align-items:center; justify-content:center;
  border:1px solid {HA}; background:{BG}; color:{HA}; cursor:pointer; }}
.sd-eye svg {{ width:15px; height:15px; pointer-events:none; }}
.sd-eye .o2, .sd-off .sd-eye .o1 {{ display:none; }}
/* thème de couleur de chaque module : les couleurs des SVG (attributs) suivent les variables du module */
.sd-mod [stroke="{SF}"] {{ stroke:var(--m-bg); }} .sd-mod [stroke="{AC}"] {{ stroke:var(--m-ac); }}
.sd-mod [stroke="{TX}"] {{ stroke:var(--m-tx); }} .sd-mod [stroke="{MU}"] {{ stroke:var(--m-mu); }} .sd-mod [stroke="{LN}"] {{ stroke:var(--m-ln); }}
.sd-mod [stroke="{WA}"] {{ stroke:var(--m-wa); }} .sd-mod [stroke="{A2}"] {{ stroke:var(--m-a2); }}
.sd-mod [fill="{AC}"] {{ fill:var(--m-ac); }} .sd-mod [fill="{TX}"] {{ fill:var(--m-tx); }}
/* hauteur imposée (en cases) : le module garde exactement cette hauteur, son contenu est coupé s'il dépasse */

.sd-rs {{ position:absolute; right:-10px; bottom:-10px; z-index:7; width:26px; height:26px; cursor:nwse-resize; touch-action:none;
  background:linear-gradient(135deg, transparent 0 50%, {HA} 50% 100%); }}
.sd-rs:hover, .sd-rs:focus-visible, .sd-resize .sd-rs {{ background:linear-gradient(135deg, transparent 0 50%, {AC} 50% 100%); outline:none; }}
.sd-resize::before {{ content:attr(data-size); position:absolute; right:8px; bottom:16px; z-index:8; padding:2px 8px; background:{HA}; color:#FFFFFF;
  font-family:{FB}; font-size:12px; font-weight:700; letter-spacing:.1em; white-space:nowrap; pointer-events:none; }}
.sd-grid.sd-resizing {{ background-image:
  repeating-linear-gradient(90deg, rgba(164,86,30,.10) 0 calc((100% - 176px) / 12), transparent calc((100% - 176px) / 12) calc((100% - 176px) / 12 + 16px)); }}
.sd-mod.sd-resize {{ outline:2px solid {AC} !important; transition:none; }}
.sd-col {{ position:absolute; top:-12px; right:48px; z-index:6; width:28px; height:22px; padding:0; display:flex; align-items:center; justify-content:center;
  border:1px solid {HA}; background:{BG}; cursor:pointer; }}
.sd-col:hover, .sd-col:focus-visible {{ background:{HA}; outline:none; }}
.sd-sqlb {{ position:absolute; top:-12px; right:82px; z-index:6; height:22px; padding:0 7px; border:1px solid {HA}; background:{BG}; cursor:pointer;
  font-family:{FH}; font-size:9px; font-weight:700; letter-spacing:.12em; color:{HA}; }}
.sd-sqlb:hover, .sd-sqlb:focus-visible {{ background:{HA}; color:#FFFFFF; outline:none; }}
/* temps de chargement du module (mode disposition) : vert < 0,3 s, ambre < 1 s, rouge au-delà */
.sd-ms {{ position:absolute; top:-12px; left:42px; z-index:6; height:22px; display:inline-flex; align-items:center; padding:0 8px; border:1px solid currentColor;
  background:{BG}; font-family:{FH}; font-size:9px; font-weight:700; letter-spacing:.08em; white-space:nowrap; cursor:default; }}
.sd-ms-ok {{ color:#3E9B6B; }} .sd-ms-moy {{ color:#C98A1E; }} .sd-ms-lent {{ color:#C2453A; }}
/* 29 · AUDITING (proposition B) : liste des tables et détail fusionnés ; la table choisie s'ouvre comme un onglet de classeur */
.aud {{ display:grid; grid-template-columns:minmax(270px,4fr) 8fr; grid-template-rows:minmax(0,1fr); border:1px solid {LN}; min-height:360px; flex:1 1 0; }}   /* remplit la hauteur du module, sans la dépasser */
.aud-r .sd-scroll {{ flex:1 1 auto; min-height:0; overflow:auto; }}   /* détail de la table : défile verticalement */
.aud-g {{ padding:6px 0; border-right:1px solid {LN}; min-height:0; overflow-y:auto; }}
.aud-gh, .aud-t {{ display:grid; grid-template-columns:1fr 56px 74px; gap:6px; align-items:center; padding:6px 14px; }}
.aud-t {{ position:relative; padding:10px 14px; border-top:1px solid {LN}; cursor:pointer; font-family:{FB}; font-size:14px; color:{TX}; }}
.aud-t:hover {{ background:rgba(255,255,255,.04); }}
.aud-t.on {{ background:#262F3A; box-shadow:inset 4px 0 0 var(--c); margin-right:-1px; z-index:1; }}
.aud-r {{ background:#262F3A; padding:12px 16px; min-width:0; min-height:0; overflow:hidden; display:flex; flex-direction:column; }}
.aud-d {{ display:none; min-height:0; flex:1; flex-direction:column; }} .aud-d.on {{ display:flex; }}
.aud-dh {{ display:flex; justify-content:space-between; align-items:center; gap:10px; padding-bottom:8px; border-bottom:1px solid {LN}; }}
.aud-tb {{ width:100%; border-collapse:collapse; font-family:{FB}; font-size:14px; color:{TX}; }}
.aud-tb th {{ text-align:left; font-size:11px; letter-spacing:.18em; color:{MU}; font-weight:700; padding:7px 6px; border-bottom:1px solid {LN};
  position:sticky; top:0; z-index:1; background:#262F3A; box-shadow:0 1px 0 {LN}; }}   /* titres des colonnes fixes pendant le défilement */
.aud-tb td {{ padding:7px 6px; border-top:1px solid {LN}; vertical-align:top; white-space:nowrap; }}
.aud-tag {{ display:inline-block; padding:1px 6px; border:1px solid; font-size:11px; letter-spacing:.08em; font-weight:700; white-space:nowrap; }}
@media (max-width:900px) {{ .aud {{ grid-template-columns:1fr; }} .aud-g {{ border-right:0; border-bottom:1px solid {LN}; }} .aud-t.on {{ margin-right:0; }} }}
/* catégories du module : étiquette + menu des onglets où il apparaît aussi */
.sd-catb {{ position:absolute; top:-12px; right:124px; z-index:6; height:22px; padding:0 6px; display:flex; align-items:center; gap:4px;
  border:1px solid {HA}; background:{BG}; color:{HA}; cursor:pointer; }}
.sd-catb svg {{ width:13px; height:13px; pointer-events:none; }}
.sd-catb b {{ font-family:{FH}; font-size:9px; font-weight:700; pointer-events:none; }}
.sd-catb:hover, .sd-catb:focus-visible, .sd-cat-open .sd-catb {{ background:{HA}; color:#FFFFFF; outline:none; }}
.sd-catm {{ display:none; position:absolute; top:14px; right:96px; z-index:30; flex-direction:column; gap:4px; padding:10px 12px; min-width:190px;
  background:{SF}; border:1px solid {HA}; box-shadow:0 12px 26px rgba(15,20,26,.4); }}
.sd-mod.sd-cat-open {{ z-index:30; }}
.sd-cat-open .sd-catm {{ display:flex; }}
.sd-cato {{ display:flex; align-items:center; gap:8px; padding:6px 6px; border:0; background:transparent; cursor:pointer; text-align:left;
  font-family:{FB}; font-size:14px; font-weight:700; letter-spacing:.08em; color:{MU}; }}
.sd-cato:hover {{ background:rgba(255,255,255,.06); color:{TX}; }}
.sd-cato-c {{ flex:none; width:14px; height:14px; border:1.5px solid {LN}; }}
.sd-cato.sd-on {{ color:{TX}; }}
.sd-cato-tdb {{ margin-bottom:4px; padding-bottom:9px; border-bottom:1px solid {LN}; }}
.sd-cato.sd-on .sd-cato-c {{ background:{AC}; border-color:{AC}; box-shadow:inset 0 0 0 2px {SF}; }}
/* fenêtre « requête SQL » (créée par le composant de disposition) */
#sd-sqlmodal {{ position:fixed; inset:0; z-index:100001; display:flex; align-items:center; justify-content:center; background:rgba(15,20,26,.55); }}
#sd-sqlmodal .sq-box {{ position:relative; width:min(880px, 92vw); max-height:84vh; display:flex; flex-direction:column; gap:12px; padding:20px 24px;
  background:{SF}; border:1px solid {LN}; {CLIP} }}
#sd-sqlmodal .sq-box::before {{ content:""; position:absolute; left:0; right:0; top:0; height:6px; background-image:{HATCH}; }}
#sd-sqlmodal .sq-head {{ display:flex; align-items:center; gap:12px; padding-bottom:10px; border-bottom:1px solid {LN};
  font-family:{FH}; font-size:14px; font-weight:700; letter-spacing:.14em; color:{TX}; }}
#sd-sqlmodal .sq-head b {{ color:{AC}; font-weight:700; }}
#sd-sqlmodal .sq-head span {{ margin-left:auto; font-family:{FB}; font-size:12px; letter-spacing:.2em; color:{MU}; }}
#sd-sqlmodal pre {{ margin:0; flex:1; min-height:0; overflow:auto; padding:14px 16px; background:#141A21; border:1px solid {LN};
  font-family:Consolas,'Cascadia Mono',monospace; font-size:13px; line-height:1.55; color:{TX}; white-space:pre; tab-size:4; }}
#sd-sqlmodal pre .kw {{ color:{AC}; font-weight:700; }}
#sd-sqlmodal pre .cm {{ color:{MU}; font-style:italic; }}
#sd-sqlmodal pre .st {{ color:#9BD4A7; }}
#sd-sqlmodal .sq-btns {{ display:flex; justify-content:flex-end; gap:10px; }}
#sd-sqlmodal button {{ height:30px; padding:0 16px; border:1px solid {LN}; background:transparent; cursor:pointer;
  font-family:{FH}; font-size:11px; font-weight:700; letter-spacing:.14em; color:{TX}; }}
#sd-sqlmodal button.sq-copy {{ background:{AC}; border-color:{AC}; color:#FFFFFF; }}
#sd-sqlmodal button:hover {{ filter:brightness(1.15); }}
.sd-dot {{ display:block; width:13px; height:13px; border:1px solid rgba(0,0,0,.25); pointer-events:none; }}
.sd-pal {{ display:none; position:absolute; top:14px; right:30px; z-index:30; flex-direction:column; gap:8px; padding:10px 12px;
  background:#FFFFFF; border-top:3px solid {HA}; box-shadow:0 10px 26px rgba(31,39,48,.35); }}
.sd-mod.sd-pal-open {{ z-index:30; }}
.sd-mod.sd-pal-open .sd-pal {{ display:flex; }}
.sd-pal-t {{ font-family:{FB}; font-size:11px; font-weight:700; letter-spacing:.2em; color:{HM}; }}
.sd-pal-l {{ display:grid; grid-template-columns:repeat(5, 30px); gap:6px 8px; }}
.sd-pal-s {{ grid-column:1 / -1; font-family:{FB}; font-size:10px; font-weight:700; letter-spacing:.2em; color:{MARK}; margin-top:2px; }}
.sd-sw {{ width:30px; height:30px; padding:2px; border:1px solid transparent; background:transparent; cursor:pointer; }}
.sd-sw .sd-dot {{ width:24px; height:24px; }}
.sd-sw:hover, .sd-sw:focus-visible {{ border-color:{HA}; outline:none; }}
.sd-sw.sd-on {{ border:2px solid {HA}; padding:1px; }}
.sd-off .sd-eye .o2 {{ display:block; }}
/* barre du mode disposition : pastille flottante (proposition 5, animation 3 « déploiement »), sous les onglets,
   au-dessus des modules ; elle reste visible en haut quand on fait défiler la page */
[class*="st-key-bandeau_dispo"] {{ position:sticky !important; top:202px; z-index:1000; width:max-content !important; max-width:96vw; margin:6px auto 4px;
  background:{SF}; border-radius:999px; padding:8px 8px 8px 18px !important; gap:0; overflow:hidden;
  box-shadow:0 14px 30px rgba(15,20,26,.38), 0 3px 8px rgba(15,20,26,.25);
  opacity:1; animation:none; }}
/* Streamlit enveloppe la barre dans un « stLayoutWrapper » de sa seule hauteur : c'est lui qui doit coller en haut,
   sinon la barre défile avec la page. Elle reste ainsi à sa place sous les onglets quand on descend. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-bandeau_dispo"]) {{ position:sticky; top:202px; z-index:1000; }}
/* la barre reste cachée le temps que la page se recompose : le composant la fait alors partir du bouton DISPOSITION
   (si le composant ne répond pas, elle apparaît d'elle-même au bout de 2,6 s) */
@keyframes sdmontre {{ to {{ opacity:1; }} }}
/* puis elle flotte : monte et descend doucement, l'ombre s'élargit quand elle est plus haute (animation 02) */
@keyframes sdflotte {{ 0%, 100% {{ transform:translateY(0); box-shadow:0 14px 30px rgba(15,20,26,.38), 0 3px 8px rgba(15,20,26,.25); }}
  50% {{ transform:translateY(-6px); box-shadow:0 22px 38px rgba(15,20,26,.28), 0 5px 12px rgba(15,20,26,.2); }} }}
/* déploiement : un point cuivre au milieu de la capsule, qui s'ouvre des deux côtés à la fois */
@keyframes sdcap {{ 0% {{ clip-path:circle(7px at 50% 50%); background:{AC}; }} 14% {{ clip-path:circle(7px at 50% 50%); background:{AC}; }}
  30% {{ background:{SF}; }} 100% {{ clip-path:circle(75% at 50% 50%); background:{SF}; }} }}
[class*="st-key-bandeau_dispo"] [data-testid="stHorizontalBlock"] {{ gap:0 !important; flex-wrap:nowrap !important; width:max-content; align-items:center; }}
[class*="st-key-bandeau_dispo"] [data-testid="stColumn"] {{ flex:none !important; width:auto !important; min-width:0 !important; }}

@keyframes sdcapt {{ from {{ opacity:0; }} to {{ opacity:1; }} }}
[class*="st-key-bandeau_dispo"] [data-testid="stElementContainer"]:has(style) {{ display:none; }}
[class*="st-key-bandeau_dispo"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {{ gap:0; }}
[class*="st-key-bandeau_dispo"] [data-testid="stMarkdownContainer"] {{ margin:0 !important; }}   /* Streamlit y met une marge basse de -16 px */
[class*="st-key-bandeau_dispo"] [data-testid="stMarkdownContainer"] > div {{ margin:0; }}
.sd-cap-dot {{ flex:none; width:8px; height:8px; border-radius:50%; background:{AC}; animation:sdpouls 1.6s ease-in-out infinite; }}
/* voyant qui clignote : une onde cuivre part du point (animation 01) */
@keyframes sdpouls {{ 0%, 100% {{ box-shadow:0 0 0 0 rgba(224,138,74,.75); opacity:1; }} 50% {{ opacity:.55; }}
  60% {{ box-shadow:0 0 0 8px rgba(224,138,74,0); }} }}
/* séparateur, puis groupe CENTRÉ | ÉTENDU dans un seul contour arrondi */
[class*="st-key-bandeau_dispo"] [data-testid="stColumn"]:nth-child(2) {{ margin-left:10px; padding-left:10px !important; border-left:1px solid {LN}; }}
[class*="st-key-bandeau_dispo"] button {{ min-height:0; height:auto; width:auto !important; border-radius:999px !important; padding:6px 12px; }}
[class*="st-key-bandeau_dispo"] button p {{ font-family:{FH} !important; font-size:8px !important; font-weight:700; letter-spacing:.14em; white-space:nowrap;
  margin:0 !important; line-height:1 !important; text-align:center; }}
/* textes centrés en hauteur et en largeur dans chaque bouton (l'espacement des lettres ajoute un vide à droite : compensé à gauche) */
[class*="st-key-bandeau_dispo"] button {{ display:inline-flex !important; align-items:center !important; justify-content:center !important; }}
[class*="st-key-bandeau_dispo"] button > div, [class*="st-key-bandeau_dispo"] button [data-testid="stMarkdownContainer"] {{ display:flex; align-items:center;
  justify-content:center; margin:0 !important; padding:0 !important; line-height:1; }}
[class*="st-key-bandeau_dispo"] button p {{ padding-left:.14em; }}
[class*="st-key-btn_page_centre"] button, [class*="st-key-btn_page_etendu"] button {{ border:1px solid {LN} !important; }}
[class*="st-key-btn_page_centre"] button {{ border-radius:999px 0 0 999px !important; border-right:0 !important; }}
[class*="st-key-btn_page_etendu"] button {{ border-radius:0 999px 999px 0 !important; border-left:0 !important; }}
[class*="st-key-btn_dispo_defaut"] button {{ background:transparent; border:0; color:{MU}; margin:0 6px; }}
[class*="st-key-btn_dispo_defaut"] button:hover {{ background:{LN}; color:{TX}; }}
[class*="st-key-btn_dispo_fin"] button {{ background:{AC}; border:0; color:#FFFFFF; padding:8px 18px; }}
[class*="st-key-btn_dispo_fin"] button:hover {{ background:#C9742F; color:#FFFFFF; }}
[class*="st-key-btn_dispo_fin"] button p {{ color:#FFFFFF !important; font-size:9px !important; letter-spacing:.16em; }}
/* en mode disposition, la barre arrive d'abord ; les modules n'apparaissent qu'une fois la barre ouverte (data-sd-pret),
   l'un après l'autre (le composant les libère au bout de 4,5 s au plus, même si l'animation de la barre n'a pas pu se jouer) */
/* entrée en mode disposition (proposition 05) : rien ne disparaît.
   1. au clic, les modules se floutent et descendent (classe sd-entree posée tout de suite, avant la réponse de Streamlit) ;
   2. la barre se forme au-dessus d'eux ; 3. une fois la barre complète, les modules (en édition) redeviennent nets */
/* fluidité : le flou et la descente s'appliquent à la grille entière (un seul calque pour le navigateur, pas un par module),
   et le flottement des modules est suspendu tant qu'ils sont floutés */
.sd-grid {{ will-change:auto; }}
html.sd-entree .sd-grid:not(.sd-edit) {{ translate:0 40px; filter:blur(3px); will-change:translate, filter;
  transition:translate .45s cubic-bezier(.2,.7,.2,1), filter .25s ease; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"]) .sd-grid.sd-edit {{ filter:blur(3px); will-change:filter; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"]) .sd-grid.sd-edit .sd-mod {{ animation-play-state:paused; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit {{ filter:none; transition:filter .35s ease; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit .sd-mod {{ animation-play-state:running; }}
/* TERMINÉ : en attendant la réponse de Streamlit, la barre et les commandes d'édition disparaissent tout de suite */
html.sd-sortie [class*="st-key-bandeau_dispo"], html.sd-sortie [data-testid="stLayoutWrapper"]:has(> [class*="st-key-bandeau_dispo"]) {{ display:none !important; }}
html.sd-sortie .sd-grid.sd-edit {{ pointer-events:none; }}
html.sd-sortie .sd-grid.sd-edit .sd-mod > :is(.sd-eye, .sd-col, .sd-pal, .sd-rs, .sd-sqlb, .sd-ms, .sd-catb, .sd-catm, .sd-hdl, .sd-tools) {{ display:none !important; }}
html.sd-sortie .sd-grid.sd-edit .sd-mod {{ outline:none !important; }}
html.sd-sortie .sd-grid.sd-edit .sd-mod::after {{ display:none !important; }}
/* mode disposition : plus de barre, un petit bouton TERMINÉ en haut à droite, à la place du bouton ⠿ DISPOSITION ;
   il ne prend pas de place dans la page et reste visible quand on fait défiler */
[class*="st-key-bandeau_dispo"], html.sd-lat [class*="st-key-bandeau_dispo"] {{ position:sticky !important; top:204px !important; width:100% !important; max-width:none !important;
  height:0 !important; min-height:0 !important; margin:0 !important; padding:0 !important; background:transparent !important; box-shadow:none !important;
  border-radius:0 !important; overflow:visible !important; clip-path:none !important; animation:none !important; transform:none !important; z-index:1000; }}
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-bandeau_dispo"]) {{ top:204px !important; height:0 !important; }}
[class*="st-key-bandeau_dispo"] [data-testid="stElementContainer"] {{ position:absolute; right:0; top:-4px; width:auto !important; }}   /* juste sous le bandeau du haut, à droite */
[class*="st-key-bandeau_dispo"] [class*="st-key-btn_dispo_defaut"] {{ right:132px !important; }}
[class*="st-key-btn_dispo_defaut"] button {{ border-radius:0 !important; padding:0 14px !important; height:30px !important; min-height:0 !important;
  background:{SF} !important; border:1px solid {AC} !important; margin:0 !important; }}
[class*="st-key-btn_dispo_defaut"] button:hover {{ background:#2B3542 !important; }}
[class*="st-key-btn_dispo_defaut"] button p {{ font-family:{FH} !important; font-size:9px !important; letter-spacing:.14em; color:{AC} !important; white-space:nowrap; }}   /* remonté sur la ligne des onglets, à droite */
[class*="st-key-btn_dispo_fin"] button {{ border-radius:0 !important; padding:0 16px !important; background:{AC} !important; border:0 !important;
  box-shadow:0 6px 16px rgba(15,20,26,.3); min-height:0 !important; height:30px !important; }}
[class*="st-key-btn_dispo_fin"] button:hover {{ background:#C9742F !important; }}
[class*="st-key-btn_dispo_fin"] button p {{ font-family:{FH} !important; font-size:10px !important; letter-spacing:.16em; color:#FFFFFF !important; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"]) .sd-grid.sd-edit {{ margin-top:36px !important; }}
html:not(.sd-flash) [role="tabpanel"]:has([class*="st-key-bandeau_dispo"]) .sd-grid.sd-edit {{ filter:none !important; }}   /* place pour les boutons au-dessus */
/* mode disposition : pas de languette ALERTES sur le côté gauche (ni pendant l'entrée dans le mode) */
html.sd-dispo .sd-tiroir {{ display:none !important; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"]) .sd-grid.sd-edit .sd-mod {{ animation-play-state:running !important; }}
/* Streamlit grise les éléments pendant qu'il recalcule la page : désactivé, la page reste nette */
[data-testid="stElementContainer"][data-stale="true"], [data-stale="true"] {{ opacity:1 !important; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit .sd-mod:nth-child(2) {{ transition-delay:.04s; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit .sd-mod:nth-child(3) {{ transition-delay:.08s; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit .sd-mod:nth-child(4) {{ transition-delay:.12s; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit .sd-mod:nth-child(5) {{ transition-delay:.16s; }}
[role="tabpanel"]:has([class*="st-key-bandeau_dispo"][data-sd-pret]) .sd-grid.sd-edit .sd-mod:nth-child(6) {{ transition-delay:.2s; }}
/* module 12 (fil d'actualité) : le dernier événement glisse en place */
.sd-neuf {{ animation:sdneuf .6s cubic-bezier(.2,.7,.2,1) both; }}
@keyframes sdneuf {{ from {{ opacity:0; transform:translateY(-12px); }} to {{ opacity:1; transform:none; }} }}
/* en mode disposition, le quadrillage du fond est flouté */
html.sd-dispo [data-testid="stAppViewContainer"]::before {{ filter:blur(3px); opacity:.75; }}
[data-testid="stAppViewContainer"]::before {{ transition:filter .4s, opacity .4s; }}
.sd-eye:hover, .sd-eye:focus-visible {{ background:{HA}; color:#FFFFFF; outline:none; }}
.sd-off > div:first-child {{ opacity:.28; filter:grayscale(1); }}
.sd-edit .sd-mod.sd-off {{ outline-color:{MARK}; }}
.sd-edit .sd-mod.sd-off::after {{ background:{MARK}; }}
.sd-edit .sd-mod.sd-off .sd-eye {{ background:{HA}; color:#FFFFFF; }}
@media (max-width: 1100px) {{ .sd-grid .sd-mod {{ grid-column:span 12 !important; grid-row-start:auto !important; }} }}
.sd-edit .sd-mod {{ cursor:grab; user-select:none; outline:1px dashed {HA}; outline-offset:5px; transition:transform .15s; }}
.sd-edit .sd-mod:hover {{ outline-style:solid; }}
.sd-edit .sd-mod::after {{ content:"⠿"; position:absolute; top:-12px; left:14px; z-index:5; width:24px; height:22px; display:flex; align-items:center;
  justify-content:center; background:{HA}; color:#FFFFFF; font-size:14px; pointer-events:none; }}
.sd-edit .sd-mod.sd-drag {{ opacity:.35; outline-color:{RED}; }}
.sd-dragging .sd-mod:not(.sd-drag) {{ transform:scale(.985); }}
/* en mode disposition, les modules flottent doucement, chacun à son rythme (arrêté pendant un glisser ou un étirement) */
.sd-edit .sd-mod {{ animation:sdmodflotte 3.4s ease-in-out infinite; }}
.sd-edit .sd-mod:nth-child(2n) {{ animation-delay:-1.1s; animation-duration:3.8s; }}
.sd-edit .sd-mod:nth-child(3n) {{ animation-delay:-2.3s; animation-duration:3.1s; }}
@keyframes sdmodflotte {{ 0%, 100% {{ translate:0 0; }} 50% {{ translate:0 -5px; }} }}
.sd-edit .sd-mod:hover, .sd-dragging .sd-mod, .sd-resizing .sd-mod, .sd-edit .sd-mod.sd-pal-open {{ animation-play-state:paused; }}
[data-testid="stElementContainer"]:has(iframe[title*="sonde_disposition"]) {{ display:none; }}
/* ---- apparition en cascade (jouée une seule fois, à l'ouverture) */
@keyframes mcfu {{ from {{ opacity:0; transform:translateY(18px); }} to {{ opacity:1; transform:none; }} }}
@keyframes mcarc {{ from {{ stroke-dashoffset:290; }} to {{ stroke-dashoffset:0; }} }}
@keyframes mcrise {{ from {{ transform:scaleY(0); }} to {{ transform:scaleY(1); }} }}
.mc-fu {{ animation:mcfu .6s cubic-bezier(.2,.7,.2,1) both; }}
.mc-arc {{ animation:mcarc 1.1s ease-out both; }}
.mc-rise {{ animation:mcrise .45s ease-out both; transform-origin:bottom; }}
</style>
""")

# session déjà ouverte dans ce navigateur (cookie signé) : ni écran de démarrage ni écran de connexion
if not st.session_state.get("cookie_lu", False) and not DEMO:     # démo : écran de connexion à chaque visite
    st.session_state["cookie_lu"] = True
    if not st.session_state.get("utilisateur"):
        try:
            deja = lire_jeton(st.context.cookies.get(COOKIE))
        except Exception:
            deja = None
        if deja:
            st.session_state.update(utilisateur=deja, login_anime=True)   # l’animation de démarrage se joue aussi dans ce cas
            if (lire_theme(deja) or THEME_DEFAUT) != THEME_UI:        # thème enregistré pour ce compte : la page repart avec ses couleurs
                st.session_state["theme_ui"] = lire_theme(deja) or THEME_DEFAUT
                st.rerun()
if st.session_state.pop("poser_cookie", False) and st.session_state.get("utilisateur") and not DEMO:
    with entete:
        components.html(cookie_js(jeton_session(st.session_state["utilisateur"]), DUREE_SESSION), height=0)
if st.session_state.pop("effacer_cookie", False):
    with entete:
        components.html(cookie_js("", 0), height=0)

# écran de démarrage « Sonar » : après chaque connexion, y compris à la réouverture d'une session mémorisée
if st.session_state.get("utilisateur") and not st.session_state.get("splash_vu", False):
    with entete:
        import streamlit.components.v1 as components
        show("""<style>
iframe[title="st.iframe"] {{ position:fixed !important; inset:0 !important; width:100vw !important; height:100vh !important;
  border:0 !important; z-index:999999 !important; pointer-events:none;
  animation:sndhide .6s ease-in 9s forwards; }}
@keyframes sndhide {{ to {{ opacity:0; visibility:hidden; }} }}
</style>""".replace("{{", "{").replace("}}", "}"))
        components.html(splash_html(), height=0)
        st.session_state["splash_vu"] = True
    # le navigateur joue l'écran de démarrage pendant que le serveur attend : la page (lourde à afficher) n'arrive
    # qu'à la fin de l'animation, qui reste fluide au lieu de se disputer le processeur avec la construction de la page
    time.sleep(5.2)
    ANIM["offset"] = 0.6   # la cascade des modules suit aussitôt la fin de l'écran de démarrage



# --------------------------------------------------------------------------- installation : assistant de premier lancement et licence

def _est_local() -> bool:
    """Vrai si la page est ouverte sur le serveur lui-même (l'assistant d'installation n'est accessible que là)."""
    try:
        ip = st.context.ip_address
    except Exception:
        ip = None
    return ip in (None, "", "127.0.0.1", "::1", "localhost") or str(ip).startswith("127.")


def tester_sql(cfg: dict) -> tuple[bool, list]:
    """Connexion avec ces réglages puis lecture des tables utiles. Renvoie (réussite, [(libellé, ok, détail)])."""
    res = []
    try:
        cx = pyodbc.connect(chaine_odbc(cfg), timeout=8, readonly=True)
    except Exception as ex:
        msg = str(ex)
        if "18456" in msg:
            msg = "identifiant ou mot de passe SQL refusé"
        elif any(k in msg for k in ("08001", "HYT00", "TCP Provider", "Named Pipes", "Login timeout")):
            msg = "serveur introuvable ou injoignable (nom, instance, pare-feu, port 1433)"
        elif "4060" in msg:
            msg = "base de données introuvable ou accès refusé"
        return False, [("Connexion au serveur", False, msg[:300])]
    res.append(("Connexion au serveur", True, f"pilote {pick_driver(cfg)}"))
    ok = True
    schema = (cfg.get("schema") or "dbo")
    for t in ("USERS", "SESSIONS", "DOCLOCK"):
        try:
            cur = cx.cursor()
            cur.execute(f"SELECT COUNT(*) FROM {ident(schema)}.{ident(t)}")
            res.append((f"Lecture de {t}", True, f"{cur.fetchone()[0]} ligne(s)"))
        except Exception as ex:
            ok = False
            res.append((f"Lecture de {t}", False, str(ex)[:200]))
    for lib, sql in (("Vue de l’état du serveur (onglet BASE DE DONNÉES)", "SELECT TOP 1 1 FROM sys.dm_os_sys_info"),
                     ("Lecture de msdb (sauvegardes)", "SELECT TOP 1 1 FROM msdb.dbo.backupset")):
        try:
            cx.cursor().execute(sql).fetchall()
            res.append((lib, True, "accordé"))
        except Exception:
            res.append((lib, None, "non accordé — facultatif, voir le script SQL fourni"))
    cx.close()
    return ok, res


# ---- suivi des connexions : table SESSIONS_LOG + déclencheur TR_SESSIONS_SONDE sur SESSIONS (écrit dans Mercator :
#      demande un compte SQL administrateur, saisi pour l'occasion et jamais enregistré)
SUIVI_LOT = [
"""IF OBJECT_ID(N'[dbo].[SESSIONS_LOG]', N'U') IS NULL
BEGIN
    CREATE TABLE [dbo].[SESSIONS_LOG](
        [ID] [char](10) NOT NULL CONSTRAINT [DF_SESSIONS_LOG_ID] DEFAULT (''),
        [NOM] [char](30) NOT NULL CONSTRAINT [DF_SESSIONS_LOG_NOM] DEFAULT (''),
        [MACHINE] [char](30) NOT NULL CONSTRAINT [DF_SESSIONS_LOG_MACHINE] DEFAULT (''),
        [MOMENT] [datetime] NOT NULL CONSTRAINT [DF_SESSIONS_LOG_MOMENT] DEFAULT (((1)/(1))/(1900)),
        [INACTIF] [bit] NOT NULL CONSTRAINT [DF_SESSIONS_LOG_INACTIF] DEFAULT ((0)),
        [SPID] [int] NOT NULL CONSTRAINT [DF_SESSIONS_LOG_SPID] DEFAULT ((0)),
        [MACHINE2] [char](30) NOT NULL CONSTRAINT [DF_SESSIONS_LOG_MACHINE2] DEFAULT (''),
        [CONNEXION] [char](3) NOT NULL CONSTRAINT [DF_SESSIONS_LOG_CONNEXION] DEFAULT ('')
    ) ON [PRIMARY]
END""",
"""IF OBJECT_ID(N'[dbo].[TR_SESSIONS_SONDE]', N'TR') IS NOT NULL
    DROP TRIGGER [dbo].[TR_SESSIONS_SONDE]""",
"""CREATE TRIGGER [dbo].[TR_SESSIONS_SONDE]
ON [dbo].[SESSIONS]
AFTER INSERT, UPDATE, DELETE NOT FOR REPLICATION
AS
insert into SESSIONS_LOG (ID,NOM,MACHINE,MOMENT,INACTIF,SPID,MACHINE2,CONNEXION)
select ID,NOM,MACHINE,getdate(),INACTIF,SPID,MACHINE2,'OFF' from deleted where deleted.nom<>'NOT LOGGED IN' and deleted.INACTIF=0

insert into SESSIONS_LOG (ID,NOM,MACHINE,MOMENT,INACTIF,SPID,MACHINE2,CONNEXION)
select INSERTED.ID,INSERTED.NOM,INSERTED.MACHINE,getdate(),INSERTED.INACTIF,INSERTED.SPID,INSERTED.MACHINE2,'ON' from inserted left outer join deleted on (deleted.id=inserted.id) where inserted.nom<>'NOT LOGGED IN'and inserted.INACTIF=0 and deleted.INACTIF=0

insert into SESSIONS_LOG (ID,NOM,MACHINE,MOMENT,INACTIF,SPID,MACHINE2,CONNEXION)
select INSERTED.ID,INSERTED.NOM,INSERTED.MACHINE,getdate(),INSERTED.INACTIF,INSERTED.SPID,INSERTED.MACHINE2,'ON' from inserted inner join deleted on (deleted.id=inserted.id) where inserted.nom<>'NOT LOGGED IN'and inserted.INACTIF=0 and deleted.INACTIF=1""",
]


def etat_suivi(cfg: dict) -> dict | None:
    """{'table': bool, 'trigger': bool, 'lignes': int} lu avec le compte de SONDE ; None si la base est injoignable."""
    try:
        cx = pyodbc.connect(chaine_odbc(cfg), timeout=8, readonly=True)
        r = cx.cursor().execute("SELECT OBJECT_ID(N'[dbo].[SESSIONS_LOG]', N'U'), OBJECT_ID(N'[dbo].[TR_SESSIONS_SONDE]', N'TR')").fetchone()
        n = cx.cursor().execute("SELECT COUNT(*) FROM [dbo].[SESSIONS_LOG]").fetchone()[0] if r[0] else 0
        cx.close()
        return {"table": r[0] is not None, "trigger": r[1] is not None, "lignes": int(n)}
    except Exception:
        return None


def installer_suivi(cfg: dict, admin: dict) -> tuple[bool, str]:
    c = {**cfg, **admin}
    odbc = chaine_odbc(c).replace("ApplicationIntent=ReadOnly;", "")
    try:
        cx = pyodbc.connect(odbc, timeout=10, autocommit=True)
    except Exception as ex:
        return False, ("identifiant ou mot de passe administrateur refusé" if "18456" in str(ex) else str(ex)[:300])
    try:
        cur = cx.cursor()
        for lot in SUIVI_LOT:
            cur.execute(lot)
        return True, "table SESSIONS_LOG et déclencheur TR_SESSIONS_SONDE en place"
    except Exception as ex:
        msg = str(ex)
        if "262" in msg or "permission" in msg.lower() or "refus" in msg.lower():
            return False, "ce compte n’a pas le droit de créer des tables et des déclencheurs (db_owner ou db_ddladmin requis)"
        return False, msg[:300]
    finally:
        cx.close()


def bloc_suivi(cle: str, cfg: dict, qui: str = "installation"):
    """État du suivi des connexions et installation avec un compte administrateur SQL (non enregistré)."""
    et = etat_suivi(cfg) if cfg.get("serveur") and cfg.get("base") else None
    if et is None:
        show(f'<div style="font-family:{FB};font-size:14px;color:{MU}">Testez d’abord la connexion à Mercator.</div>')
        return
    pret = et["table"] and et["trigger"]
    show(f'<div style="font-family:{FB};font-size:14px;color:{TX};margin-bottom:6px">'
         f'Table SESSIONS_LOG : <b style="color:{"#3FD08A" if et["table"] else "#E8B54A"}">{"présente · " + str(et["lignes"]) + " ligne(s)" if et["table"] else "absente"}</b>'
         f' · Déclencheur TR_SESSIONS_SONDE : <b style="color:{"#3FD08A" if et["trigger"] else "#E8B54A"}">{"actif" if et["trigger"] else "absent"}</b></div>'
         f'<div style="font-family:{FB};font-size:13px;color:{MU};margin-bottom:8px">Le suivi enregistre chaque connexion et déconnexion à Mercator '
         f'(historique, modules Calendrier et Connexions par heure). Il crée une table et un déclencheur <b>dans la base Mercator</b> : '
         f'un compte SQL administrateur est demandé pour cette seule opération et n’est pas enregistré. '
         f'{"Réinstaller recrée le déclencheur à l’identique ; l’historique est conservé." if pret else ""}</div>')
    with st.form(f"{cle}_suivi", clear_on_submit=True, border=False):
        a, b, c = st.columns([1.2, 1.2, 1], vertical_alignment="bottom")
        win = a.checkbox("Compte Windows du service", key=f"{cle}_sw")
        u = b.text_input("Administrateur SQL (ex. sa)", key=f"{cle}_su")
        pw = c.text_input("Mot de passe", type="password", key=f"{cle}_sp")
        if st.form_submit_button("RÉINSTALLER LE SUIVI" if pret else "INSTALLER LE SUIVI DES CONNEXIONS"):
            ok, msg = installer_suivi(cfg, {"auth_windows": win, "utilisateur": u.strip(), "mot_de_passe": pw})
            st.session_state[f"{cle}_suivi_res"] = (ok, msg)
            if ok and qui != "installation":
                journal_compte(qui, "*", "suivi des connexions installé dans Mercator")
            st.rerun()
    r = st.session_state.get(f"{cle}_suivi_res")
    if r:
        show(f'<div role="status" style="margin-top:6px;padding:8px 12px;border-left:3px solid {"#3FD08A" if r[0] else WA};'
             f'background:{"rgba(63,208,138,.12)" if r[0] else "rgba(255,90,95,.14)"};font-family:{FB};font-size:14px;color:{TX}">'
             f'{"Suivi installé : " if r[0] else "Échec : "}{e(r[1])}</div>')


def instances_locales() -> list[str]:
    """Instances SQL Server installées sur ce serveur (registre Windows) : « localhost » ou « localhost\\NOM »."""
    res = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            i = 0
            while True:
                try:
                    nom = winreg.EnumValue(k, i)[0]
                except OSError:
                    break
                res.append("localhost" if nom.upper() == "MSSQLSERVER" else f"localhost\\{nom}")
                i += 1
    except Exception:
        pass
    return res


def _cx_admin(cfg: dict, base: str = "master"):
    c = {**cfg, "base": base}
    return pyodbc.connect(chaine_odbc(c).replace("ApplicationIntent=ReadOnly;", ""), timeout=10, autocommit=True)


def bases_mercator(cfg_admin: dict) -> tuple[bool, list | str]:
    """Bases du serveur qui contiennent les tables Mercator USERS, SESSIONS et DOCLOCK."""
    try:
        cx = _cx_admin(cfg_admin)
    except Exception as ex:
        m = str(ex)
        return False, ("identifiant ou mot de passe refusé" if "18456" in m else
                       "serveur introuvable ou injoignable" if any(k in m for k in ("08001", "HYT00", "TCP Provider", "Named Pipes")) else m[:300])
    try:
        cur = cx.cursor()
        noms = [r[0] for r in cur.execute("SELECT name FROM sys.databases WHERE database_id > 4 AND state = 0 ORDER BY name").fetchall()]
        ok = []
        for n in noms:
            q = n.replace("]", "]]")
            try:
                r = cur.execute(f"SELECT CASE WHEN OBJECT_ID(N'[{q}].[dbo].[USERS]') IS NOT NULL AND OBJECT_ID(N'[{q}].[dbo].[SESSIONS]') IS NOT NULL "
                                f"AND OBJECT_ID(N'[{q}].[dbo].[DOCLOCK]') IS NOT NULL THEN 1 ELSE 0 END").fetchone()[0]
                if r:
                    ok.append(n)
            except Exception:
                pass
        return True, ok
    finally:
        cx.close()


def _mdp_sql() -> str:
    import secrets as _s
    alpha = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(_s.choice(alpha) for _ in range(22)) + _s.choice("!#%*+-=") + _s.choice("23456789") + "aZ"


def preparer_base(cfg_admin: dict, base: str, creer_lecture: bool, suivi: bool) -> tuple[bool, list, dict | None]:
    """Avec le compte administrateur SQL (non enregistré) : crée le compte SONDE_LECTURE (lecture seule, mot de passe
    aléatoire), installe le suivi des connexions, puis vérifie la lecture. Renvoie (réussite, étapes, config de lecture)."""
    etapes, login, mdp = [], "SONDE_LECTURE", _mdp_sql()
    qb = base.replace("]", "]]")
    try:
        cx = _cx_admin(cfg_admin)
    except Exception as ex:
        return False, [("Connexion administrateur", False, str(ex)[:250])], None
    cur = cx.cursor()

    def pas(lib, sql, oblig=True):
        try:
            for x in ([sql] if isinstance(sql, str) else sql):
                cur.execute(x)
            etapes.append((lib, True, "fait"))
            return True
        except Exception as ex:
            etapes.append((lib, False if oblig else None, str(ex).split("]")[-1][:200]))
            return False

    ok = True
    if creer_lecture:
        ok &= pas("Compte SQL SONDE_LECTURE (mot de passe aléatoire, enregistré chiffré)", [
            f"IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'{login}') "
            f"CREATE LOGIN [{login}] WITH PASSWORD = N'{mdp}', DEFAULT_DATABASE = [{qb}], CHECK_POLICY = ON, CHECK_EXPIRATION = OFF "
            f"ELSE ALTER LOGIN [{login}] WITH PASSWORD = N'{mdp}', CHECK_EXPIRATION = OFF"])
        pas("Vue de l’état du serveur", f"GRANT VIEW SERVER STATE TO [{login}]", oblig=False)
        ok &= pas(f"Lecture seule sur la base {base}", [
            f"USE [{qb}]",
            f"IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'{login}') CREATE USER [{login}] FOR LOGIN [{login}]",
            f"EXEC sp_addrolemember N'db_datareader', N'{login}'"])
        pas("Tailles et statistiques de la base", [f"USE [{qb}]", f"GRANT VIEW DATABASE STATE TO [{login}]", f"GRANT VIEW DEFINITION TO [{login}]"], oblig=False)
        pas("Historique des sauvegardes (msdb)", ["USE [msdb]",
            f"IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'{login}') CREATE USER [{login}] FOR LOGIN [{login}]"]
            + [f"GRANT SELECT ON dbo.{t} TO [{login}]" for t in ("backupset", "backupmediafamily", "sysjobs", "sysjobhistory", "suspect_pages")],
            oblig=False)
    if suivi:
        pas("Suivi des connexions (SESSIONS_LOG + déclencheur)", [f"USE [{qb}]"] + SUIVI_LOT, oblig=False)
    cx.close()
    if not ok:
        return False, etapes, None
    lect = {k: v for k, v in cfg_admin.items() if k not in ("utilisateur", "mot_de_passe", "auth_windows")}
    lect.update(base=base, auth_windows=not creer_lecture and bool(cfg_admin.get("auth_windows")),
                utilisateur=login if creer_lecture else cfg_admin.get("utilisateur", ""),
                mot_de_passe=mdp if creer_lecture else cfg_admin.get("mot_de_passe", ""))
    ok_t, res = tester_sql(lect)
    etapes += res
    return ok_t, etapes, (lect if ok_t else None)


def etape_connexion_auto() -> dict | None:
    """Étape 01 de l'assistant : tout est préparé avec un compte administrateur SQL ; renvoie la config de lecture prête."""
    inst = instances_locales()
    show(f'<div style="font-family:{FB};font-size:14px;color:{MU};margin-bottom:8px">SONDE se connecte une seule fois avec un compte '
         f'<b>administrateur SQL</b> (sa ou un compte Windows administrateur) pour tout préparer : il crée son propre compte '
         f'<b>en lecture seule</b> avec un mot de passe aléatoire, et installe le suivi des connexions. Le compte administrateur '
         f'n’est jamais enregistré.</div>')
    a, b = st.columns([1.3, 1])
    choix = a.selectbox("Serveur SQL", inst + ["Autre serveur…"], key="au_inst") if inst else "Autre serveur…"
    serveur = choix if choix != "Autre serveur…" else a.text_input("Serveur SQL (NOM\\INSTANCE ou adresse,port)", key="au_srv")
    mode = b.radio("Compte administrateur", ["Compte SQL (sa…)", "Compte Windows de SONDE"], key="au_mode", horizontal=False)
    u, p = "", ""
    if mode.startswith("Compte SQL"):
        c, d = st.columns(2)
        u = c.text_input("Administrateur SQL", value="sa", key="au_u")
        p = d.text_input("Mot de passe", type="password", key="au_p")
    adm = {"serveur": (serveur or "").strip(), "auth_windows": not mode.startswith("Compte SQL"), "utilisateur": u.strip(),
           "mot_de_passe": p, "encrypt": "yes", "trust_server_certificate": "yes"}
    if st.button("RECHERCHER LES BASES MERCATOR", key="au_cherche"):
        st.session_state["au_bases"] = bases_mercator(adm)
    r = st.session_state.get("au_bases")
    if r and not r[0]:
        _rapport_test([("Connexion administrateur", False, r[1])])
    if r and r[0]:
        if not r[1]:
            _rapport_test([("Bases Mercator", False, "aucune base avec les tables USERS, SESSIONS et DOCLOCK sur ce serveur")])
            return None
        base = st.selectbox("Base Mercator", r[1], key="au_base")
        show(f'<div style="font-family:{FB};font-size:14px;color:{TX};margin:4px 0">✓ Création du compte SQL en lecture seule <b>SONDE_LECTURE</b></div>')
        suiv = st.checkbox("Installer le suivi des connexions (table SESSIONS_LOG + déclencheur sur SESSIONS)", value=True, key="au_suivi")
        if st.button("PRÉPARER LA BASE", key="au_prep", type="primary"):
            st.session_state["au_prep_res"] = preparer_base(adm, base, True, suiv)
    pr = st.session_state.get("au_prep_res")
    if pr:
        _rapport_test(pr[1])
        if pr[0]:
            show(f'<div role="status" style="margin-top:6px;padding:8px 12px;border-left:3px solid #3FD08A;background:rgba(63,208,138,.12);'
                 f'font-family:{FB};font-size:14px;color:{TX}">Connexion à Mercator prête.</div>')
            return pr[2]
    return None


def _rapport_test(res: list):
    for lib, ok, det in res:
        col = "#3FD08A" if ok else WA if ok is False else "#E8B54A"
        sym = "✓" if ok else "✕" if ok is False else "!"
        show(f'<div style="display:flex;gap:10px;padding:5px 0;font-family:{FB};font-size:14px;color:{TX}">'
             f'<b style="color:{col};width:14px">{sym}</b><span style="flex:1">{e(lib)}</span>'
             f'<span style="color:{MU}">{e(det)}</span></div>')


def formulaire_sql(cle: str, val: dict) -> dict:
    """Champs de connexion à la base Mercator ; renvoie la configuration saisie."""
    a, b = st.columns([1.4, 1])
    serveur = a.text_input("Serveur SQL (nom ou adresse, éventuellement \\INSTANCE ou ,port)", value=val.get("serveur", ""), key=f"{cle}_srv")
    base = b.text_input("Base de données Mercator", value=val.get("base", ""), key=f"{cle}_base")
    win = st.radio("Authentification", ["Compte SQL", "Compte Windows du service"], horizontal=True, key=f"{cle}_auth",
                   index=1 if str(val.get("auth_windows", "")).lower() in ("true", "1", "yes") else 0)
    util, mdp = val.get("utilisateur", ""), ""
    if win == "Compte SQL":
        c, d = st.columns(2)
        util = c.text_input("Utilisateur SQL (lecture seule conseillée : SONDE_LECTURE)", value=util, key=f"{cle}_user")
        mdp = d.text_input("Mot de passe SQL" + (" (laisser vide pour garder l’actuel)" if val.get("mot_de_passe") else ""),
                           type="password", key=f"{cle}_mdp")
    chiffre = st.checkbox("Chiffrer la liaison avec SQL Server (certificat du serveur accepté tel quel)",
                          value=str(val.get("encrypt", "yes")).lower() in ("yes", "true", "1"), key=f"{cle}_enc")
    return {"serveur": serveur.strip(), "base": base.strip(), "auth_windows": win != "Compte SQL",
            "utilisateur": util.strip(), "mot_de_passe": mdp or (val.get("mot_de_passe", "") if win == "Compte SQL" else ""),
            "encrypt": "yes" if chiffre else "no", "trust_server_certificate": "yes",
            **({"driver": val["driver"]} if val.get("driver") else {})}


def _style_assistant():
    show(f"""<style>
.st-key-as_panneau {{ background:#181E25; padding:24px 28px 28px; box-shadow:0 22px 54px rgba(10,14,18,.45); max-width:980px; margin:40px auto 0; }}
.st-key-as_panneau label, .st-key-as_panneau label p, .st-key-as_panneau [data-testid="stWidgetLabel"] p {{ color:{MU} !important; font-family:{FB} !important; }}
.st-key-as_panneau [data-testid="stCheckbox"] label p, .st-key-as_panneau [data-testid="stRadio"] label p {{ color:{TX} !important; font-size:14px; }}
.st-key-as_panneau input, .st-key-as_panneau textarea {{ background:#10151A !important; color:{TX} !important; }}
.st-key-as_panneau [data-baseweb="input"], .st-key-as_panneau [data-baseweb="base-input"], .st-key-as_panneau [data-baseweb="textarea"] {{ background:#10151A !important; border-color:{LN} !important; }}
.st-key-as_panneau button {{ border-radius:0 !important; }}
.st-key-as_panneau :is([data-testid="stButton"], [data-testid="stFormSubmitButton"]) button {{ min-height:32px !important; padding:6px 16px !important; width:auto !important; }}
.st-key-as_panneau :is([data-testid="stButton"], [data-testid="stFormSubmitButton"]) button p {{ font-size:10px !important; letter-spacing:.14em !important; }}
.st-key-as_etape1, .st-key-as_etape2, .st-key-as_etape3, .st-key-as_etape4 {{ background:{SF}; padding:14px 18px; }}
</style>""")


def _titre_etape(n: str, t: str, sous: str = ""):
    show(f'<div style="margin:20px 0 8px;display:flex;align-items:baseline;gap:12px"><span style="font-family:{FH};font-size:13px;color:{AC}">{n}</span>'
         f'<span style="font-family:{FH};font-size:12px;letter-spacing:.16em;color:{TX}">{t}</span>'
         + (f'<span style="font-family:{FB};font-size:13px;color:{MU}">{sous}</span>' if sous else "") + '</div>')


def _entete_assistant(titre: str, sous: str):
    show(f'<div style="display:flex;align-items:center;gap:16px">{logo_sonde_clair(40)}<div>'
         f'<div style="font-family:{FH};font-size:20px;letter-spacing:.16em;color:{TX}">SONDE <span style="font-family:{FB};font-size:13px;color:{MU};letter-spacing:.04em">by</span> '
         f'<img src="{QITO_CLAIR}" alt="QITO" style="height:14px;vertical-align:baseline"></div>'
         f'<div style="font-family:{FB};font-size:14px;color:{MU};margin-top:4px">{titre} · version {SC.VERSION}</div></div></div>'
         f'<p style="font-family:{FB};font-size:15px;color:{TX};margin:14px 0 0">{sous}</p>')


def assistant_installation():
    _style_assistant()
    with st.container(key="as_panneau"):
        _entete_assistant("Assistant d’installation",
                          "Bienvenue. Trois réglages et SONDE est prêt : la connexion à la base Mercator, le compte administrateur"
                          + (" et la clé de licence." if SC.licence_requise() else "."))
        if not _est_local():
            show(f'<p style="font-family:{FB};font-size:15px;color:#E8B54A;margin-top:18px">Pour des raisons de sécurité, l’installation se termine '
                 f'<b>sur le serveur lui-même</b> : ouvrez <b>http://localhost:{st.get_option("server.port")}</b> dans un navigateur du serveur.</p>')
            return
        _titre_etape("01", "CONNEXION À MERCATOR", "préparée automatiquement ; SONDE ne fait ensuite que lire")
        with st.container(key="as_etape1"):
            cfg_auto = etape_connexion_auto()
            with st.expander("Utiliser plutôt un compte SQL existant (sans compte administrateur)"):
                cfg_man = formulaire_sql("as", {"encrypt": "yes"})
                if st.button("TESTER CE COMPTE", key="as_test"):
                    st.session_state["as_res"] = tester_sql(cfg_man)
                if st.session_state.get("as_res"):
                    _rapport_test(st.session_state["as_res"][1])
            cfg = cfg_auto or cfg_man
        _titre_etape("02", "CLIENT")
        with st.container(key="as_etape2"):
            client = st.text_input("Nom de l’entreprise (affiché dans SONDE)", key="as_client")
        _titre_etape("03", "COMPTE ADMINISTRATEUR", "il crée ensuite les autres comptes et leurs droits")
        with st.container(key="as_etape3"):
            a, b, c = st.columns(3)
            adm = a.text_input("Identifiant", value="admin", key="as_adm")
            p1 = b.text_input("Mot de passe (8 caractères minimum)", type="password", key="as_p1", autocomplete="new-password")
            p2 = c.text_input("Confirmer le mot de passe", type="password", key="as_p2", autocomplete="new-password")
        lic = ""
        if SC.licence_requise():
            _titre_etape("04", "LICENCE", "clé fournie par QITO")
            with st.container(key="as_etape4"):
                show(f'<div style="font-family:{FB};font-size:14px;color:{MU};margin-bottom:6px">Identifiant de ce serveur, à communiquer à QITO pour une licence liée à la machine : '
                     f'<b style="font-family:ui-monospace,Consolas,monospace;color:{AC};user-select:all">{SC.id_machine()}</b></div>')
                lic = st.text_area("Clé de licence", height=90, key="as_lic")
        if st.button("TERMINER L’INSTALLATION", key="as_fin", type="primary"):
            erreurs = []
            ok_sql, res = tester_sql(cfg)
            st.session_state["as_res"] = (ok_sql, res)
            i = adm.strip().lower()
            if not ok_sql:
                erreurs.append("la connexion à Mercator ne fonctionne pas encore (voir le test ci-dessus)")
            if not re.fullmatch(r"[a-z0-9._-]{2,32}", i):
                erreurs.append("identifiant administrateur invalide (lettres sans accent, chiffres, . _ -)")
            if len(p1) < 8 or p1 != p2:
                erreurs.append("mot de passe administrateur trop court ou les deux saisies diffèrent")
            v = SC.verifier_licence(lic)
            if not v["ok"]:
                erreurs.append(f"licence : {v['motif']}")
            if erreurs:
                st.session_state["as_err"] = erreurs
            else:
                SC.ecrire_config(cfg, {"schema": "dbo"}, client.strip(), "".join(lic.split()))
                m = datetime.now().isoformat(timespec="seconds")
                with _verrou_base, _base() as cx:
                    cx.execute("INSERT OR REPLACE INTO comptes VALUES (?, ?, 'admin', ?, 1, 0, ?, 'installation', ?, NULL)",
                               (i, empreinte_mdp(p1), json.dumps(DROITS_ADMIN), m, m))
                    cx.execute("INSERT INTO journal_comptes (moment, par, ident, action) VALUES (?, 'installation', ?, 'compte administrateur créé')", (m, i))
                for k in [k for k in st.session_state if str(k).startswith(("as_", "au_"))]:
                    del st.session_state[k]
                st.session_state["installation_finie"] = True
                st.rerun()
            st.rerun()
        for err in st.session_state.get("as_err", []):
            show(f'<div role="alert" style="margin-top:8px;padding:9px 12px;background:rgba(255,90,95,.14);border-left:3px solid {WA};'
                 f'font-family:{FB};font-size:14px;color:{TX}">{e(err)}</div>')


def ecran_licence(v: dict):
    _style_assistant()
    with st.container(key="as_panneau"):
        _entete_assistant("Licence", f"SONDE ne peut pas démarrer : {e(v.get('motif', 'licence invalide'))}.")
        show(f'<div style="font-family:{FB};font-size:14px;color:{MU};margin:14px 0 6px">Identifiant de ce serveur : '
             f'<b style="font-family:ui-monospace,Consolas,monospace;color:{AC};user-select:all">{SC.id_machine()}</b> — '
             f'communiquez-le à QITO avec le nom du client pour obtenir une nouvelle clé.</div>')
        lic = st.text_area("Nouvelle clé de licence", height=90, key="lic_nouvelle")
        if st.button("ENREGISTRER LA CLÉ", key="lic_ok", type="primary"):
            n = SC.verifier_licence(lic)
            if n["ok"]:
                SC.maj_config(licence="".join(lic.split()))
                st.rerun()
            show(f'<div role="alert" style="margin-top:8px;padding:9px 12px;background:rgba(255,90,95,.14);border-left:3px solid {WA};'
                 f'font-family:{FB};font-size:14px;color:{TX}">Clé refusée : {e(n["motif"])}.</div>')


if CONFIG is None or not comptes():
    assistant_installation()
    st.stop()
LICENCE = SC.verifier_licence(CONFIG.get("licence", ""))
if not LICENCE["ok"]:
    ecran_licence(LICENCE)
    st.stop()

# --------------------------------------------------------------------------- écran de connexion

if not st.session_state.get("utilisateur"):
    ecran_connexion()
    st.stop()

# --------------------------------------------------------------------------- barre latérale

refresh = 30   # rafraîchissement automatique (s) ; plus de panneau latéral : la déconnexion est en haut à droite


def _deconnecter():
    for k in ("utilisateur", "intro_jouee", "login_anime", "splash_vu", "focus_demarrage", "onglet_depart"):
        st.session_state.pop(k, None)
    st.session_state["effacer_cookie"] = True


# --------------------------------------------------------------------------- page

try:
    _, DRIVER = get_engine()
except Exception as ex:
    show_error(ex)
    st.stop()

first_view = not st.session_state.get("intro_jouee", False)
ANIM["on"] = first_view
# largeur de la page propre à l'utilisateur : étendue (par défaut) ou centrée comme au début
# (placé avant l'en-tête : entre l'en-tête et les onglets, chaque élément ajoute un écart qui décalerait le bandeau)
show("<style>.block-container { max-width:1320px !important; margin-left:auto; margin-right:auto; }</style>"
     if lire_page(st.session_state["utilisateur"]) == "centre" else "<style>/* page étendue */</style>")
show(header(DRIVER))
# ---- comptes : bouton rond à gauche de la déconnexion, panneau qui remplace le contenu des onglets
def _bascule_comptes():
    st.session_state["cp_ouvert"] = not st.session_state.get("cp_ouvert", False)
    st.session_state.pop("cp_msg", None)


ICONE_COMPTES = "data:image/svg+xml;utf8," + quote_plus(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#E8ECF0" stroke-width="2" stroke-linecap="square">'
    '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5"/>'
    '<path d="M17 4.5a3.5 3.5 0 0 1 0 7M19.5 14.8c1.2.9 1.9 2.6 2 5.2"/></svg>').replace("+", "%20")
ICONE_COMPTES_B = ICONE_COMPTES.replace("E8ECF0", "FFFFFF")
UTIL = st.session_state["utilisateur"]
CPT = compte(UTIL)
if not CPT or not CPT["actif"]:          # compte supprimé ou désactivé pendant la session : retour à l'écran de connexion
    _deconnecter()
    st.rerun()
DROITS_U = droits(UTIL)
cp_ouvert = st.session_state.get("cp_ouvert", False) or bool(CPT["changer_mdp"])
# droits du compte : commandes masquées (styles réunis avec ceux de l'en-tête : un seul bloc, pas d'écart en plus)
_css_droits = []
if not DROITS_U["actions"]["traiter"]:
    _css_droits.append("[data-al-act] { display:none !important; }")
if not DROITS_U["actions"]["export"]:
    _css_droits.append(".sd-csv17 { display:none !important; }")
if not DROITS_U["actions"]["sql"]:
    _css_droits.append(".sd-sqlb, .sd-ms { display:none !important; }")
if not DROITS_U["actions"]["disposition"]:
    _css_droits.append(".st-key-btn_dispo, .sd-goto-dispo { display:none !important; }")
    st.session_state["mode_dispo"] = False

# déconnexion et comptes : boutons fantômes, icônes blanches, trait cuivre au survol (proposition 1) avec icône d'arrêt cuivre, en haut à droite à côté de l'opérateur
show(f"""<style>
.sd-hdr header > :last-child {{ margin-right:54px; }}
.st-key-btn_deco {{ position:sticky !important; top:32px; height:0 !important; min-height:0 !important; margin-top:-72px; margin-bottom:56px; z-index:63; width:100% !important; }}
.st-key-btn_deco button {{ position:absolute; right:0; top:2px; width:36px !important; min-height:36px; height:36px; padding:0 !important;
  border:0 !important; border-radius:0 !important; background:transparent url("{ICONE_ARRET_B}") center / 17px 17px no-repeat !important;
  box-shadow:none; transition:box-shadow .2s, background-color .2s; overflow:visible; }}
.st-key-btn_deco button::after {{ content:"SE DÉCONNECTER"; position:absolute; right:-4px; top:calc(100% + 8px); transform:translateY(-4px);
  padding:5px 9px; background:{TX}; color:{SF}; font-family:{FB}; font-size:10px; font-weight:700; letter-spacing:.16em; white-space:nowrap;
  opacity:0; pointer-events:none; transition:opacity .18s, transform .18s; }}
.st-key-btn_deco button:hover::after, .st-key-btn_deco button:focus-visible::after {{ opacity:1; transform:none; }}
.st-key-btn_deco button::before, .st-key-btn_cpt button::before {{ content:""; position:absolute; left:8px; right:8px; bottom:2px; height:2px; background:{AC};
  transform:scaleX(0); transition:transform .2s cubic-bezier(.2,.7,.2,1); }}
.st-key-btn_deco button:hover::before, .st-key-btn_cpt button:hover::before {{ transform:scaleX(1); }}
.st-key-btn_deco button:hover {{ background-color:transparent !important; box-shadow:none; }}
.st-key-btn_deco button:focus-visible {{ outline:2px solid {AC}; outline-offset:2px; }}
.st-key-btn_deco button [data-testid="stMarkdownContainer"] {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }}
[data-testid="stSidebar"], [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"] {{ display:none !important; }}
.sd-hdr header > :last-child {{ margin-right:92px !important; }}
.st-key-btn_cpt {{ position:sticky !important; top:32px; height:0 !important; min-height:0 !important; margin-top:-72px; margin-bottom:56px; z-index:63; width:100% !important; }}
.st-key-btn_cpt button {{ position:absolute; right:44px; top:2px; width:36px !important; min-height:36px; height:36px; padding:0 !important;
  border:0 !important; border-radius:0 !important; background:transparent url("{ICONE_COMPTES_B}") center / 18px 18px no-repeat !important;
  box-shadow:none; transition:box-shadow .2s, background-color .2s; overflow:visible; }}
.st-key-btn_cpt button::after {{ content:"{'COMPTES ET DROITS' if DROITS_U['admin'] else 'MON COMPTE'}"; position:absolute; right:-4px; top:calc(100% + 8px); transform:translateY(-4px);
  padding:5px 9px; background:{TX}; color:{SF}; font-family:{FB}; font-size:10px; font-weight:700; letter-spacing:.16em; white-space:nowrap;
  opacity:0; pointer-events:none; transition:opacity .18s, transform .18s; }}
.st-key-btn_cpt button:hover::after, .st-key-btn_cpt button:focus-visible::after {{ opacity:1; transform:none; }}
.st-key-btn_cpt button:hover {{ background-color:transparent !important; }}
{'.st-key-btn_cpt button::before { transform:scaleX(1); }' if cp_ouvert else ''}
.st-key-btn_cpt button:focus-visible {{ outline:2px solid {AC}; outline-offset:2px; }}
.st-key-btn_cpt button [data-testid="stMarkdownContainer"] {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }}
{" ".join(_css_droits)}
</style>""")
st.button("Se déconnecter", key="btn_deco", on_click=_deconnecter, help=None)

st.button("Comptes et droits" if DROITS_U["admin"] else "Mon compte", key="btn_cpt", on_click=_bascule_comptes,
          disabled=bool(CPT["changer_mdp"]))


def _ligne_titre(t: str, sous: str = ""):
    show(f'<div style="margin:18px 0 6px;font-family:{FB};font-size:10px;font-weight:700;letter-spacing:.3em;color:{MU}">{t}'
         + (f'<span style="margin-left:12px;letter-spacing:.04em;font-weight:500;text-transform:none">{e(sous)}</span>' if sous else "") + '</div>')


def _message(cle: str = "cp_msg"):
    m = st.session_state.get(cle)
    if m:
        ok, txt = m
        show(f'<div role="status" style="margin:8px 0;padding:9px 12px;background:{"rgba(63,208,138,.12)" if ok else "rgba(255,90,95,.14)"};'
             f'border-left:3px solid {"#3FD08A" if ok else WA};font-family:{FB};font-size:14px;color:{TX}">{txt}</div>')


def panneau_comptes(force: bool):
    show(f"""<style>
.st-key-cp_panneau {{ background:#181E25; padding:20px 24px 24px; box-shadow:0 22px 54px rgba(10,14,18,.45); margin-top:64px;
  animation:sdcpin .35s cubic-bezier(.2,.7,.2,1) both; }}
@keyframes sdcpin {{ from {{ opacity:0; transform:translateY(10px); }} to {{ opacity:1; transform:none; }} }}
[data-testid="stAppViewContainer"]::before {{ filter:blur(3px); }}
.st-key-cp_panneau label, .st-key-cp_panneau label p, .st-key-cp_panneau [data-testid="stWidgetLabel"] p {{ color:{MU} !important; font-family:{FB} !important; }}
.st-key-cp_panneau [data-testid="stCheckbox"] label p, .st-key-cp_panneau [data-testid="stRadio"] label p {{ color:{TX} !important; font-size:14px; }}
.st-key-cp_panneau input {{ background:#10151A !important; color:{TX} !important; }}
.st-key-cp_panneau [data-baseweb="input"], .st-key-cp_panneau [data-baseweb="base-input"] {{ background:#10151A !important; border-color:{LN} !important; }}
.st-key-cp_panneau button {{ border-radius:0 !important; }}
.st-key-cp_panneau :is([data-testid="stButton"], [data-testid="stFormSubmitButton"]) button {{ min-height:30px !important; height:auto !important; padding:5px 14px !important; width:auto !important; }}
.st-key-cp_panneau :is([data-testid="stButton"], [data-testid="stFormSubmitButton"]) button p {{ font-size:10px !important; letter-spacing:.14em !important; white-space:nowrap; }}
.st-key-cp_panneau [data-testid="stButton"], .st-key-cp_panneau [data-testid="stFormSubmitButton"] {{ width:auto !important; }}
.st-key-cp_panneau [class*="st-key-cpl_"] [data-testid="stButton"] {{ display:flex; justify-content:flex-end; }}
.st-key-cp_panneau [data-testid="stButton"] button:disabled {{ opacity:.4; border-color:{LN} !important; }}
.st-key-cp_panneau [data-testid="stButton"] button:disabled p {{ color:{MU} !important; }}
.st-key-cp_panneau [class*="st-key-cpl_"] {{ background:{SF}; padding:4px 12px; margin-top:-14px; border-top:1px solid #2B3540; }}
.st-key-cp_panneau [class*="st-key-cpl_"].cp-sel, .st-key-cp_panneau [class*="st-key-cpl_"]:has(button[kind="primary"]) {{ box-shadow:inset 3px 0 0 {AC}; }}
.st-key-cp_edit, .st-key-cp_mdp, .st-key-cp_nouveau {{ background:{SF}; padding:14px 16px; }}
.st-key-cp_panneau [data-testid="stForm"] {{ border:0; padding:0; }}
</style>""")
    with st.container(key="cp_panneau"):
        h1, h2 = st.columns([5, 1], vertical_alignment="center")
        titre = "CHANGEMENT DE MOT DE PASSE OBLIGATOIRE" if force else ("COMPTES ET DROITS" if DROITS_U["admin"] else "MON COMPTE")
        h1.markdown(f'<div style="font-family:{FH};font-size:15px;letter-spacing:.14em;color:{TX}">{titre}</div>'
                    f'<div style="font-family:{FB};font-size:13px;color:{MU};margin-top:4px">Connecté en tant que <b style="color:{AC}">{e(UTIL)}</b>'
                    f' · {"administrateur" if DROITS_U["admin"] else "utilisateur"}</div>', unsafe_allow_html=True)
        if not force:
            h2.button("✓ FERMER", key="cp_fermer", on_click=_bascule_comptes, use_container_width=True)
        _message()

        # -- mon mot de passe (tout le monde)
        _ligne_titre("MON MOT DE PASSE", "le mot de passe provisoire doit être remplacé avant d’utiliser SONDE" if force else "")
        with st.container(key="cp_mdp"):
            with st.form("cp_form_mdp", clear_on_submit=True, border=False):
                a, b, c = st.columns(3)
                ancien = a.text_input("Mot de passe actuel", type="password", autocomplete="current-password")
                n1 = b.text_input("Nouveau mot de passe (8 caractères minimum)", type="password", autocomplete="new-password")
                n2 = c.text_input("Confirmer le nouveau mot de passe", type="password", autocomplete="new-password")
                if st.form_submit_button("CHANGER MON MOT DE PASSE"):
                    if not verifier(UTIL, ancien):
                        st.session_state["cp_msg"] = (False, "Mot de passe actuel incorrect.")
                    elif len(n1) < 8:
                        st.session_state["cp_msg"] = (False, "Le nouveau mot de passe doit faire au moins 8 caractères.")
                    elif n1 != n2:
                        st.session_state["cp_msg"] = (False, "Les deux saisies du nouveau mot de passe ne correspondent pas.")
                    elif n1 == ancien:
                        st.session_state["cp_msg"] = (False, "Le nouveau mot de passe doit être différent de l’actuel.")
                    else:
                        maj_compte(UTIL, UTIL, "mot de passe changé", empreinte=empreinte_mdp(n1), changer_mdp=0)
                        st.session_state["cp_msg"] = (True, "Mot de passe changé.")
                        st.session_state["poser_cookie"] = True     # la session reste ouverte avec la nouvelle signature
                        if force:
                            st.session_state["cp_ouvert"] = False
                    st.rerun()
        if force or not DROITS_U["admin"]:
            return

        # -- liste des comptes
        tous = lire_comptes()
        sel = st.session_state.get("cp_sel")
        _ligne_titre("COMPTES", f"{len(tous)} compte(s) · {sum(1 for x in tous if x['role'] == 'admin')} administrateur(s)")
        ent = st.columns([2.2, 1.6, 1.2, 2.2, 1.2])
        for col, t in zip(ent, ("IDENTIFIANT", "RÔLE", "ÉTAT", "DERNIER ACCÈS", "")):
            col.markdown(f'<span style="font-family:{FB};font-size:9px;font-weight:700;letter-spacing:.2em;color:{MU}">{t}</span>', unsafe_allow_html=True)
        for x in tous:
            with st.container(key=f"cpl_{x['ident']}"):
                c1, c2, c3, c4, c5 = st.columns([2.2, 1.6, 1.2, 2.2, 1.2], vertical_alignment="center")
                c1.markdown(f'<b style="font-family:{FB};font-size:15px;color:{TX}">{e(x["ident"])}</b>'
                            + (f' <span style="font-family:{FB};font-size:12px;color:{AC}">· vous</span>' if x["ident"] == UTIL else ""), unsafe_allow_html=True)
                c2.markdown(f'<span style="font-family:{FB};font-size:9px;font-weight:700;letter-spacing:.18em;color:{AC if x["role"] == "admin" else MU}">'
                            f'{"ADMINISTRATEUR" if x["role"] == "admin" else "UTILISATEUR"}</span>', unsafe_allow_html=True)
                etat = ("DÉSACTIVÉ", WA) if not x["actif"] else ("MDP À CHANGER", "#E8B54A") if x["changer_mdp"] else ("ACTIF", "#3FD08A")
                c3.markdown(f'<span style="font-family:{FB};font-size:9px;font-weight:700;letter-spacing:.18em;color:{etat[1]}">{etat[0]}</span>', unsafe_allow_html=True)
                da = str(x["dernier_acces"] or "")
                c4.markdown(f'<span style="font-family:{FB};font-size:13px;color:{MU}">{f"{da[8:10]}/{da[5:7]}/{da[:4]} {da[11:16]}" if da else "jamais"}</span>', unsafe_allow_html=True)
                if c5.button("MODIFIER", key=f"cpb_{x['ident']}", type="primary" if sel == x["ident"] else "secondary", use_container_width=True):
                    st.session_state["cp_sel"] = None if sel == x["ident"] else x["ident"]
                    st.session_state.pop("cp_msg", None)
                    st.rerun()

        # -- édition du compte choisi
        cible = next((x for x in tous if x["ident"] == sel), None)
        if cible:
            _ligne_titre(f"DROITS DE « {cible['ident'].upper()} »")
            moi = cible["ident"] == UTIL
            dr = droits(cible["ident"])
            with st.container(key="cp_edit"):
                g, d_ = st.columns([1, 2])
                role = g.radio("Rôle", ["Utilisateur", "Administrateur"], index=1 if cible["role"] == "admin" else 0, key=f"cpr_{sel}",
                               disabled=moi, help="Vous ne pouvez pas changer votre propre rôle." if moi else None)
                actif = g.toggle("Compte actif", value=bool(cible["actif"]), key=f"cpa_{sel}", disabled=moi)
                est_admin = role == "Administrateur"
                with d_:
                    if est_admin:
                        show(f'<div style="font-family:{FB};font-size:14px;color:{MU};margin-top:6px">Un administrateur voit tous les onglets, '
                             f'a tous les droits et gère les comptes.</div>')
                    o1, o2 = st.columns(2)
                    o1.markdown(f'<span style="font-family:{FB};font-size:9px;font-weight:700;letter-spacing:.2em;color:{MU}">ONGLETS VISIBLES</span>', unsafe_allow_html=True)
                    o1.checkbox("TABLEAU DE BORD (toujours)", value=True, disabled=True, key=f"cpo_tdb_{sel}")
                    onglets = {k: o1.checkbox(lib, value=dr["onglets"][k], key=f"cpo_{k}_{sel}", disabled=est_admin) for k, lib in ONGLETS_DROITS}
                    o2.markdown(f'<span style="font-family:{FB};font-size:9px;font-weight:700;letter-spacing:.2em;color:{MU}">ACTIONS PERMISES</span>', unsafe_allow_html=True)
                    actions = {k: o2.checkbox(lib, value=dr["actions"][k], key=f"cpx_{k}_{sel}", disabled=est_admin) for k, lib in ACTIONS_DROITS}
                b1, b2, b3, b4 = st.columns(4)
                if b1.button("ENREGISTRER", key="cp_save", type="primary", use_container_width=True):
                    if not est_admin and cible["role"] == "admin" and n_admins_actifs(sauf=cible["ident"]) == 0:
                        st.session_state["cp_msg"] = (False, "Impossible : il doit rester au moins un administrateur actif.")
                    elif not actif and cible["role"] == "admin" and n_admins_actifs(sauf=cible["ident"]) == 0:
                        st.session_state["cp_msg"] = (False, "Impossible : il doit rester au moins un administrateur actif.")
                    else:
                        maj_compte(cible["ident"], UTIL, f"droits modifiés ({'admin' if est_admin else 'utilisateur'}, {'actif' if actif else 'désactivé'})",
                                   role="admin" if est_admin else "utilisateur", actif=int(actif),
                                   droits=json.dumps({"onglets": onglets, "actions": actions}))
                        st.session_state["cp_msg"] = (True, f"Droits de « {e(cible['ident'])} » enregistrés.")
                    st.rerun()
                if b2.button("RÉINITIALISER LE MOT DE PASSE", key="cp_reset", use_container_width=True, disabled=moi,
                             help="Pour votre propre compte, utilisez « Mon mot de passe »." if moi else None):
                    p = mdp_provisoire()
                    maj_compte(cible["ident"], UTIL, "mot de passe réinitialisé", empreinte=empreinte_mdp(p), changer_mdp=1)
                    st.session_state["cp_msg"] = (True, f"Mot de passe provisoire de « {e(cible['ident'])} » : "
                                                  f'<span style="font-family:ui-monospace,Consolas,monospace;font-size:16px;font-weight:700;letter-spacing:.06em;color:{AC};background:#10151A;border:1px solid {AC};padding:2px 10px;user-select:all">{p}</span> '
                                                  f"— communiquez-le à la personne ; il ne sera plus affiché. Elle devra le changer à sa connexion.")
                    st.rerun()
                conf = b4.checkbox("Confirmer la suppression", key=f"cpc_{sel}", disabled=moi)
                if b3.button("SUPPRIMER LE COMPTE", key="cp_suppr", use_container_width=True, disabled=moi or not conf):
                    if cible["role"] == "admin" and n_admins_actifs(sauf=cible["ident"]) == 0:
                        st.session_state["cp_msg"] = (False, "Impossible : il doit rester au moins un administrateur actif.")
                    else:
                        with _verrou_base, _base() as cx:
                            cx.execute("DELETE FROM comptes WHERE ident = ?", (cible["ident"],))
                        journal_compte(UTIL, cible["ident"], "compte supprimé")
                        st.session_state["cp_sel"] = None
                        st.session_state["cp_msg"] = (True, f"Compte « {e(cible['ident'])} » supprimé.")
                    st.rerun()

        # -- nouveau compte
        _ligne_titre("NOUVEAU COMPTE", "choisissez le mot de passe, ou laissez vide pour en générer un")
        with st.container(key="cp_nouveau"):
            with st.form("cp_form_nouveau", clear_on_submit=True, border=False):
                a, b = st.columns([2, 1.4], vertical_alignment="bottom")
                ident_n = a.text_input("Identifiant (lettres sans accent, chiffres, . _ -)", max_chars=32)
                role_n = b.selectbox("Rôle", ["Utilisateur", "Administrateur"])
                a2, b2 = st.columns(2)
                mdp_n = a2.text_input("Mot de passe (vide = généré automatiquement)", type="password", autocomplete="new-password")
                mdp_n2 = b2.text_input("Confirmer le mot de passe", type="password", autocomplete="new-password")
                forcer_n = st.checkbox("Obliger la personne à changer ce mot de passe à sa première connexion", value=True)
                if st.form_submit_button("CRÉER LE COMPTE"):
                    i = ident_n.strip().lower()
                    if mdp_n and len(mdp_n) < 8:
                        st.session_state["cp_msg"] = (False, "Le mot de passe doit faire au moins 8 caractères.")
                    elif mdp_n != mdp_n2:
                        st.session_state["cp_msg"] = (False, "Les deux saisies du mot de passe ne correspondent pas.")
                    elif not re.fullmatch(r"[a-z0-9._-]{2,32}", i):
                        st.session_state["cp_msg"] = (False, "Identifiant invalide : 2 à 32 caractères, lettres sans accent, chiffres, point, tiret ou souligné.")
                    elif compte(i):
                        st.session_state["cp_msg"] = (False, f"Le compte « {e(i)} » existe déjà.")
                    else:
                        choisi = bool(mdp_n)
                        p, m = (mdp_n if choisi else mdp_provisoire()), _maintenant()
                        adm = role_n == "Administrateur"
                        with _verrou_base, _base() as cx:
                            cx.execute("INSERT INTO comptes VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, NULL)",
                                       (i, empreinte_mdp(p), "admin" if adm else "utilisateur",
                                        json.dumps(DROITS_ADMIN if adm else DROITS_DEFAUT), int(forcer_n), m, UTIL, m))
                        journal_compte(UTIL, i, f"compte créé ({'admin' if adm else 'utilisateur'})")
                        st.session_state["cp_sel"] = i
                        st.session_state["cp_msg"] = (True, f"Compte « {e(i)} » créé avec le mot de passe que vous avez choisi"
                                                      + (" ; il devra être changé à la première connexion." if forcer_n else ".") if choisi else
                                                      f"Compte « {e(i)} » créé. Mot de passe généré : "
                                                      f'<span style="font-family:ui-monospace,Consolas,monospace;font-size:16px;font-weight:700;letter-spacing:.06em;color:{AC};background:#10151A;border:1px solid {AC};padding:2px 10px;user-select:all">{p}</span> '
                                                      f"— communiquez-le à la personne ; il ne sera plus affiché.")
                    st.rerun()

        # -- journal
        with _verrou_base, _base() as cx:
            j = cx.execute("SELECT moment, par, ident, action FROM journal_comptes ORDER BY id DESC LIMIT 12").fetchall()
        _ligne_titre("JOURNAL DES COMPTES", "12 dernières opérations")
        show("".join(f'<div style="display:flex;gap:14px;padding:6px 0;border-top:1px solid #2B3540;font-family:{FB};font-size:13px;color:{MU}">'
                     f'<span style="width:120px;flex:none">{m[8:10]}/{m[5:7]} {m[11:16]}</span><b style="color:{TX};width:110px;flex:none">{e(p)}</b>'
                     f'<span style="width:120px;flex:none;color:{AC}">{e(i)}</span><span>{e(a)}</span></div>' for m, p, i, a in j))

        # -- installation : version, licence, connexion SQL
        _ligne_titre("INSTALLATION", f"SONDE by QITO · version {SC.VERSION} · données dans {SC.DONNEES}")
        if DEMO:
            show(f'<div style="font-family:{FB};font-size:14px;color:{MU}">Version de démonstration : connexion SQL Server, licence et '
                 f'installation des postes sont désactivées. Toutes les données affichées sont fictives.</div>')
            return
        with st.container(key="cp_install"):
            v = SC.verifier_licence(CONFIG.get("licence", ""))
            if SC.licence_requise():
                exp = f" · expire le {date.fromisoformat(v['expire']):%d/%m/%Y}" if v.get("expire") else " · sans date d’expiration"
                show(f'<div style="font-family:{FB};font-size:14px;color:{TX}">Licence : <b style="color:{"#3FD08A" if v["ok"] else WA}">{e(v["motif"])}</b>'
                     f'{" · " + e(v.get("client", "")) if v.get("client") else ""}{exp if v["ok"] else ""}</div>'
                     f'<div style="font-family:{FB};font-size:13px;color:{MU};margin:4px 0 8px">Identifiant du serveur : '
                     f'<b style="font-family:ui-monospace,Consolas,monospace;color:{AC};user-select:all">{SC.id_machine()}</b></div>')
                with st.form("cp_form_lic", clear_on_submit=True, border=False):
                    nl = st.text_area("Remplacer la clé de licence", height=70)
                    if st.form_submit_button("ENREGISTRER LA CLÉ"):
                        n = SC.verifier_licence(nl)
                        if n["ok"]:
                            SC.maj_config(licence="".join(nl.split()))
                            journal_compte(UTIL, "*", "clé de licence remplacée")
                            st.session_state["cp_msg"] = (True, "Clé de licence enregistrée.")
                        else:
                            st.session_state["cp_msg"] = (False, f"Clé refusée : {e(n['motif'])}.")
                        st.rerun()
            else:
                show(f'<div style="font-family:{FB};font-size:14px;color:{MU}">Aucune licence demandée pour cette installation.</div>')
            with st.expander("Suivi des connexions à Mercator (SESSIONS_LOG)"):
                bloc_suivi("cps", SQL_CFG, UTIL)
            # fichier à lancer sur chaque poste : certificat HTTPS approuvé + raccourci SONDE en fenêtre d'application
            import socket as _sk
            import importlib
            import sonde_postes
            importlib.reload(sonde_postes)       # toujours la dernière version du fichier pour les postes
            _https = bool(st.get_option("server.sslCertFile"))
            _url = f"{'https' if _https else 'http'}://{_sk.gethostname().lower()}:{st.get_option('server.port')}"
            show(f'<div style="font-family:{FB};font-size:14px;color:{TX};margin:10px 0 4px">Postes de travail : un fichier à lancer une fois par poste '
                 f'(en administrateur) crée le raccourci <b>SONDE</b>, qui s’ouvre dans sa propre fenêtre'
                 + (", et approuve le certificat HTTPS du serveur" if _https else "") + f'. Adresse utilisée : <b style="color:{AC}">{_url}</b></div>')
            st.download_button("FICHIER POUR LES POSTES", sonde_postes.contenu_bat(_url).encode("ascii"),
                               file_name="installer-sonde-poste.bat", mime="application/octet-stream", key="cp_postes")
            if CONFIG.get("source") == "config":
                with st.expander("Connexion à la base Mercator"):
                    cfg = formulaire_sql("cpsql", SQL_CFG)
                    t1, t2 = st.columns([1, 1])
                    if t1.button("TESTER", key="cpsql_test"):
                        st.session_state["cpsql_res"] = tester_sql(cfg)
                    if t2.button("ENREGISTRER LA CONNEXION", key="cpsql_save"):
                        ok_sql, res = tester_sql(cfg)
                        st.session_state["cpsql_res"] = (ok_sql, res)
                        if ok_sql:
                            SC.ecrire_config(cfg)
                            get_engine.clear()
                            st.cache_data.clear()
                            journal_compte(UTIL, "*", f"connexion SQL modifiée ({cfg['serveur']} / {cfg['base']})")
                            st.session_state["cp_msg"] = (True, "Connexion à Mercator enregistrée.")
                            st.rerun()
                    if st.session_state.get("cpsql_res"):
                        _rapport_test(st.session_state["cpsql_res"][1])



if cp_ouvert:
    panneau_comptes(force=bool(CPT["changer_mdp"]))
    st.stop()

# droits : modules et onglets visibles pour ce compte
MODULES_VUE = [m for m in MODULES_VUE if not CATS_DEFAUT.get(m) or any(DROITS_U["onglets"].get(c) for c in CATS_DEFAUT[m])]

# ---- bouton « ⠿ DISPOSITION » posé au bout de la barre d'onglets (mode réorganisation de la vue d'ensemble)
def _basculer_dispo():
    st.session_state["mode_dispo"] = not st.session_state.get("mode_dispo", False)


edit = st.session_state.get("mode_dispo", False) and DROITS_U["actions"]["disposition"]
# préchargement du mode disposition (proposition 5) : chaque onglet contient déjà sa version « disposition », cachée ;
# le clic sur DISPOSITION la montre tout de suite (classe sd-dispo sur la page), le serveur suit en arrière-plan
PRE = bool(DROITS_U["actions"]["disposition"])
if edit:
    with entete:                       # repère invisible, hors du flux : « le serveur est en mode disposition »
        show('<div class="sd-srv-dispo" hidden></div>')
show(f"""<style>
[data-testid="stMain"] {{ overscroll-behavior:contain; }}
.st-key-btn_dispo {{ position:sticky !important; top:136px; width:100% !important; height:0 !important; min-height:0 !important; z-index:62; }}
/* FONDU FLOU sous la barre du haut : une bande floutée et assombrie où les modules s'effacent en passant dessous */
.st-key-btn_dispo::after {{ content:""; position:absolute; left:50%; width:100vw; transform:translateX(-50%); top:52px; height:38px;
  pointer-events:none; backdrop-filter:blur(5px); -webkit-backdrop-filter:blur(5px);
  background:linear-gradient(rgba(31,39,48,.78), rgba(214,217,221,0));
  -webkit-mask-image:linear-gradient(#000 20%, transparent); mask-image:linear-gradient(#000 20%, transparent);
  opacity:0; transition:opacity .25s; }}
html.sd-defile .st-key-btn_dispo::after {{ opacity:1; }}
/* pastille « remonter en haut » : rond ardoise avec voyant cuivre, en bas à droite, quand la page a défilé */
#sd-haut {{ position:fixed; right:28px; bottom:28px; z-index:1000; width:44px; height:44px; padding:0; border:0; border-radius:50%; cursor:pointer;
  display:flex; align-items:center; justify-content:center; background:{BSF}; color:{BTX};
  box-shadow:0 0 0 1px {BLN}, 0 10px 22px rgba(15,20,26,.4); opacity:0; transform:translateY(14px) scale(.8); pointer-events:none;
  transition:opacity .25s, transform .25s cubic-bezier(.2,.8,.2,1.3), box-shadow .2s, color .2s; }}
#sd-haut::after {{ content:""; position:absolute; right:3px; top:3px; width:8px; height:8px; border-radius:50%; background:{AC};
  border:2px solid {BSF}; animation:sdpouls 1.6s ease-in-out infinite; }}
html.sd-defile #sd-haut {{ opacity:1; transform:none; pointer-events:auto; }}
#sd-haut:hover {{ color:{AC}; box-shadow:0 0 0 1px {AC}, 0 12px 26px rgba(15,20,26,.45); }}
#sd-haut:focus-visible {{ outline:2px solid {AC}; outline-offset:3px; }}   /* seulement quand la page a défilé (classe posée par le composant) */
/* bouton DISPOSITION (proposition 3) : rond ardoise avec l'icône de grille de modules et le voyant cuivre ;
   le nom DISPOSITION apparaît à gauche au survol */
.st-key-btn_dispo button {{ position:absolute; right:-54px; top:88px;   /* à droite du premier module, à hauteur de son bord haut */ width:38px !important; min-height:38px; height:38px; padding:0 !important;
  border:0 !important; border-radius:50% !important; background:{BSF} url("{ICONE_GRILLE}") center / 16px 16px no-repeat !important;
  box-shadow:0 0 0 1px {BLN}, 0 8px 18px rgba(15,20,26,.35); transition:box-shadow .2s, background-color .2s; overflow:visible; }}
.st-key-btn_dispo button::before {{ content:""; position:absolute; right:3px; top:3px; width:8px; height:8px; border-radius:50%;
  background:{AC}; border:2px solid {BSF}; pointer-events:none; animation:sdpouls 1.6s ease-in-out infinite; }}
.st-key-btn_dispo button::after {{ content:"DISPOSITION"; position:absolute; right:calc(100% + 10px); top:50%; transform:translate(6px,-50%);
  padding:6px 10px; background:{AC}; color:#FFFFFF; font-family:{FH}; font-size:9px; font-weight:700; letter-spacing:.16em; white-space:nowrap;
  opacity:0; pointer-events:none; transition:opacity .18s, transform .18s; }}
.st-key-btn_dispo button:hover::after, .st-key-btn_dispo button:focus-visible::after {{ opacity:1; transform:translate(0,-50%); }}
.st-key-btn_dispo button:hover, .st-key-btn_dispo button:focus:hover {{ background-color:#2B3542 !important; box-shadow:0 0 0 1px {AC}, 0 10px 22px rgba(15,20,26,.4); }}
.st-key-btn_dispo button:focus-visible {{ outline:2px solid {AC}; outline-offset:2px; }}
/* le libellé reste lisible par les lecteurs d'écran mais n'est pas affiché (le rond porte l'icône) */
.st-key-btn_dispo button [data-testid="stMarkdownContainer"] {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }}
/* préchargement : version normale (.sd-v-n) et version disposition (.sd-v-e) toujours présentes ; la classe sd-dispo
   (posée au clic, puis confirmée par le serveur) choisit laquelle est visible, sans attendre */
.sd-v-e {{ display:none; }}
html.sd-dispo .sd-v-e {{ display:block; }}
html.sd-dispo .sd-v-n {{ display:none; }}
html:not(.sd-dispo) [class*="st-key-bandeau_dispo"], html:not(.sd-dispo) [data-testid="stLayoutWrapper"]:has(> [class*="st-key-bandeau_dispo"]) {{ display:none !important; }}
html.sd-dispo .st-key-btn_dispo button, html.sd-dispo .st-key-pop_al {{ display:none !important; }}
/* passage : court flou de l'arrière-plan qui redevient net ; en quittant, les modules restent flous jusqu'à l'enregistrement */
.sd-v-n .sd-grid, .sd-v-e .sd-grid {{ transition:filter .28s ease; }}
html.sd-flash .sd-grid {{ filter:blur(3px) !important; }}

</style>""")
if THEME_UI == "WORKSPACE":         # thème Workspace (proposition 5) : bandeau et onglets blancs, contenu plat
    _ico_d = ICONE_GRILLE.replace("E8ECF0", "5F6368")      # icône de grille foncée pour le bouton blanc
    show(f"""<style>
/* fond : quadrillage très léger, qui s'efface sur les côtés, en haut et en bas */
[data-testid="stAppViewContainer"]::before {{ opacity:.55;
  -webkit-mask-image:linear-gradient(90deg,transparent 0%,#000 25%,#000 75%,transparent 100%),
                     linear-gradient(180deg,transparent 0%,#000 22%,#000 72%,transparent 100%);
  -webkit-mask-composite:source-in;
          mask-image:linear-gradient(90deg,transparent 0%,#000 25%,#000 75%,transparent 100%),
                     linear-gradient(180deg,transparent 0%,#000 22%,#000 72%,transparent 100%);
          mask-composite:intersect; }}
/* bandeau entièrement blanc (logo, opérateur, onglets), fermé par un filet gris sous les onglets */
.sd-hdr::before {{ background:#FFFFFF !important; }}
.sd-hdr header h1 img {{ filter:invert(1) hue-rotate(180deg) brightness(.85); }}   /* logo QITO clair → foncé sur fond blanc */
.st-key-btn_deco button {{ background:transparent url("{ICONE_ARRET_B.replace('FFFFFF', '5F6368')}") center / 17px 17px no-repeat !important; }}
.st-key-btn_cpt button {{ background:transparent url("{ICONE_COMPTES.replace('E8ECF0', '5F6368')}") center / 18px 18px no-repeat !important; }}
.st-key-btn_deco button:hover, .st-key-btn_cpt button:hover {{ background-color:#F1F3F4 !important; border-radius:50% !important; }}
[data-testid="stTabs"] [role="tablist"] {{ background:#FFFFFF !important; box-shadow:0 0 0 100vmax #FFFFFF, 0 1px 0 100vmax #DADCE0 !important;
  clip-path:inset(0 -100vmax -1px -100vmax) !important; }}
[data-testid="stTabs"] [role="tab"] p {{ font-family:'Roboto',sans-serif !important; font-size:13.5px !important; font-weight:500 !important;
  letter-spacing:.06em !important; color:#5F6368 !important; }}
[data-testid="stTabs"] [role="tab"]:hover p {{ color:#202124 !important; }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{ color:#B8642A !important; }}
.sd-ul {{ height:3px !important; border-radius:3px 3px 0 0; }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{ box-shadow:inset 0 -3px 0 {AC}; }}
html.sd-ul-ok [data-testid="stTabs"] [role="tab"][aria-selected="true"] {{ box-shadow:none; }}
/* fondu sous la barre au défilement : blanc au lieu d'ardoise */
.st-key-btn_dispo::after {{ background:linear-gradient(rgba(255,255,255,.92), rgba(248,249,250,0)) !important; }}
/* modules : cartes blanches cerclées de gris, coins arrondis, sans ombre ni liseré de couleur en haut */
.sd-mod > div:first-child {{ border:1px solid #DADCE0 !important; border-radius:8px; box-shadow:none !important; }}
/* boutons : style Google — contour gris fin, texte cuivre, coins arrondis de 4 px, police Roboto */
.stButton button, .stDownloadButton button {{ font-family:'Roboto',sans-serif; border-radius:4px; min-height:36px; background:#FFFFFF; color:#B8642A;
  border:1px solid #DADCE0; box-shadow:none; }}
.stButton button:hover, .stDownloadButton button:hover {{ background:#FBF1EA; color:#A85A22; border-color:#E9C9B2; }}
.stButton button p, .stDownloadButton button p, .stButton button [data-testid="stMarkdownContainer"] {{ font-family:'Roboto',sans-serif !important;
  font-size:13.5px !important; font-weight:500 !important; letter-spacing:.02em !important; }}
[class*="st-key-btn_dispo_fin"] button {{ border-radius:4px !important; box-shadow:0 1px 3px rgba(60,64,67,.3) !important; }}
[class*="st-key-btn_dispo_fin"] button:hover {{ background:#A85A22 !important; }}
[class*="st-key-btn_dispo_fin"] button p, [class*="st-key-btn_dispo_defaut"] button p {{ font-size:12.5px !important; letter-spacing:.04em !important; }}
[class*="st-key-btn_dispo_defaut"] button {{ border-radius:4px !important; background:#FFFFFF !important; border:1px solid #DADCE0 !important; }}
[class*="st-key-btn_dispo_defaut"] button:hover {{ background:#FBF1EA !important; }}
/* bouton DISPOSITION et « remonter en haut » : ronds blancs cerclés de gris, icône grise */
.st-key-btn_dispo button {{ background:#FFFFFF url("{_ico_d}") center / 16px 16px no-repeat !important;
  box-shadow:0 0 0 1px #DADCE0, 0 1px 3px rgba(60,64,67,.25) !important; }}
.st-key-btn_dispo button:hover, .st-key-btn_dispo button:focus:hover {{ background-color:#F1F3F4 !important; box-shadow:0 0 0 1px {AC}, 0 2px 6px rgba(60,64,67,.3) !important; }}
.st-key-btn_dispo button::before, #sd-haut::after {{ border-color:#FFFFFF !important; }}
.st-key-btn_dispo button::after {{ font-family:'Roboto',sans-serif; font-size:11px; letter-spacing:.06em; border-radius:4px; }}
#sd-haut {{ background:#FFFFFF !important; color:#5F6368 !important; box-shadow:0 0 0 1px #DADCE0, 0 2px 6px rgba(60,64,67,.3) !important; }}
#sd-haut:hover {{ color:{AC} !important; }}
/* panneaux (comptes et droits, réglages des alertes, assistant) : cartes blanches à filet gris, ombre légère */
.st-key-cp_panneau, .st-key-rg_panneau, .st-key-as_panneau {{ background:#FFFFFF !important; border:1px solid #DADCE0 !important; border-radius:8px !important;
  box-shadow:0 1px 3px rgba(60,64,67,.3), 0 8px 24px rgba(60,64,67,.15) !important; }}
.st-key-rg_panneau .st-key-btn_regl_fin button {{ border-radius:4px !important; }}
.st-key-pop_al button {{ box-shadow:0 0 0 1px #DADCE0, 0 1px 3px rgba(60,64,67,.25) !important; }}
.st-key-pop_al button::after {{ background:#202124 !important; color:#FFFFFF !important; border-radius:4px; font-family:'Roboto',sans-serif !important; letter-spacing:.04em !important; }}
/* coins arrondis sur tous les rectangles : cases, étiquettes, barres, pastilles, tableaux, panneaux.
   Les ronds déjà définis dans le HTML (border-radius en ligne) gardent leur forme : la règle ci-dessous ne les écrase pas. */
.sd-mod :is(div,span,i,b,a,button,td,th,label,section,p,em,strong,li)[style*="background"],
.sd-mod :is(div,span,a,button,td,section)[style*="border:"], .sd-mod :is(div,span,a)[style*="border-left"],
.sd-mod button, .sd-mod [role="button"], .sd-mod input, .sd-mod select,
.aud-t, .aud-tag, .nv-c, .sd-al-c, .sd-sw, .sd-dot, .sd-tir-pan > div, [data-baseweb="tag"],
[data-testid="stExpander"] details, [data-testid="stDataFrame"], [data-testid="stAlert"] > div, [data-testid="stPopoverBody"] {{ border-radius:6px; }}
.aud {{ border-radius:8px; overflow:hidden; }}
.aud-r {{ border-radius:0 8px 8px 0; }}
.sd-tiroir {{ border-radius:0 8px 8px 0; overflow:hidden; }}
.sd-ul {{ border-radius:3px 3px 0 0 !important; }}
/* champs de saisie et listes : fond blanc, filet gris, coins arrondis */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="base-input"], [data-testid="stNumberInputContainer"] {{ border-radius:4px !important; }}
</style>""")
st.button("✓ TERMINER" if edit else "DISPOSITION", key="btn_dispo", on_click=_basculer_dispo)

# table des contrôles et niveaux (onglet NIVEAU et module 15)
CT = f"{ident(SCHEMA)}.{ident(CFG.get('table_ctl', 'CTL'))}"
SQL_CTL = f"""SELECT RTRIM(c.ID) AS ID, RTRIM(c.MODULE) AS Module, RTRIM(c.NAME) AS Controle, c.PAGE AS Page,
       COALESCE(NULLIF(RTRIM(c.LIBELLEF), ''), RTRIM(c.NAME)) AS Libelle, RTRIM(c.SOURCE) AS Source, RTRIM(c.CLASSE) AS Classe,
       c.NIVEAU AS Niveau_voir, c.NIVEAU2 AS Niveau_modifier, CAST(c.VISIBLE AS int) AS Visible
FROM {CT} c"""
SQL_NIV_USERS = f"""SELECT RTRIM(ID) AS ID, RTRIM(CODE) AS Code, RTRIM(NOM) AS Nom, NIVEAU AS Niveau FROM {U}"""


# ---- santé de la base de données : requêtes légères sur les vues système (lecture seule), mises en cache
SQL_BASE = {
    "serveur": """SELECT CAST(SERVERPROPERTY('Edition') AS nvarchar(128)) AS edition,
       CAST(SERVERPROPERTY('EngineEdition') AS int) AS moteur,
       CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(50)) AS version,
       DB_NAME() AS base,
       CAST(DATABASEPROPERTYEX(DB_NAME(), 'LastGoodCheckDbTime') AS datetime) AS checkdb""",
    "base": """SELECT recovery_model_desc AS recuperation, CAST(is_auto_shrink_on AS int) AS auto_shrink,
       CAST(is_auto_close_on AS int) AS auto_close, page_verify_option_desc AS verif_pages, compatibility_level AS compat
FROM sys.databases WHERE database_id = DB_ID()""",
    "fichiers": """SELECT f.file_id AS fid, f.name AS fichier, f.type_desc AS genre, f.physical_name AS chemin, f.size / 128.0 AS mo,
       CAST(FILEPROPERTY(f.name, 'SpaceUsed') AS float) / 128.0 AS utilise, f.max_size AS max_pages,
       f.growth AS croissance, CAST(f.is_percent_growth AS int) AS en_pourcent
FROM sys.database_files f""",
    "volumes": """SELECT DISTINCT v.volume_mount_point AS volume, v.total_bytes / 1048576.0 AS total, v.available_bytes / 1048576.0 AS libre
FROM sys.database_files f CROSS APPLY sys.dm_os_volume_stats(DB_ID(), f.file_id) v""",
    "sauvegardes": """SELECT b.type AS genre, b.backup_finish_date AS fin, b.backup_size / 1048576.0 AS mo, m.physical_device_name AS destination
FROM msdb.dbo.backupset b LEFT JOIN msdb.dbo.backupmediafamily m ON m.media_set_id = b.media_set_id
WHERE b.database_name = DB_NAME() AND b.backup_finish_date >= DATEADD(day, -60, GETDATE())
ORDER BY b.backup_finish_date DESC""",
    "taches": """SELECT j.name AS tache, CAST(j.enabled AS int) AS active, h.run_status AS resultat, h.run_date AS jour, h.run_time AS heure
FROM msdb.dbo.sysjobs j
OUTER APPLY (SELECT TOP 1 x.run_status, x.run_date, x.run_time FROM msdb.dbo.sysjobhistory x
             WHERE x.job_id = j.job_id AND x.step_id = 0 ORDER BY x.instance_id DESC) h""",
    "stats": """SELECT TOP 20 OBJECT_NAME(s.object_id) AS tbl, s.name AS stat, sp.last_updated AS maj, sp.rows AS lignes,
       sp.modification_counter AS modifs
FROM sys.stats s JOIN sys.objects o ON o.object_id = s.object_id AND o.type = 'U' AND o.is_ms_shipped = 0
CROSS APPLY sys.dm_db_stats_properties(s.object_id, s.stats_id) sp
WHERE sp.rows >= 10000 AND sp.modification_counter > sp.rows * 0.2
ORDER BY sp.modification_counter DESC""",
    "tables": """SELECT t.name AS tbl,
       (SELECT SUM(p.rows) FROM sys.partitions p WHERE p.object_id = t.object_id AND p.index_id IN (0, 1)) AS lignes,
       (SELECT SUM(a.total_pages) FROM sys.partitions p JOIN sys.allocation_units a ON a.container_id = p.partition_id
        WHERE p.object_id = t.object_id) / 128.0 AS mo,
       OBJECTPROPERTY(t.object_id, 'TableHasPrimaryKey') AS cle
FROM sys.tables t WHERE t.is_ms_shipped = 0""",
    "index_manquants": """SELECT TOP 15 OBJECT_NAME(d.object_id) AS tbl, d.equality_columns AS egal, d.inequality_columns AS ineg,
       d.included_columns AS incl, s.user_seeks + s.user_scans AS util, s.avg_user_impact AS gain,
       s.avg_total_user_cost * s.avg_user_impact * (s.user_seeks + s.user_scans) AS score
FROM sys.dm_db_missing_index_details d
JOIN sys.dm_db_missing_index_groups g ON g.index_handle = d.index_handle
JOIN sys.dm_db_missing_index_group_stats s ON s.group_handle = g.index_group_handle
WHERE d.database_id = DB_ID() ORDER BY score DESC""",
    "index_inutiles": """SELECT OBJECT_NAME(i.object_id) AS tbl, i.name AS ix, ISNULL(u.user_updates, 0) AS ecritures
FROM sys.indexes i JOIN sys.objects o ON o.object_id = i.object_id AND o.type = 'U' AND o.is_ms_shipped = 0
LEFT JOIN sys.dm_db_index_usage_stats u ON u.object_id = i.object_id AND u.index_id = i.index_id AND u.database_id = DB_ID()
WHERE i.type = 2 AND i.is_primary_key = 0 AND i.is_unique = 0 AND i.is_unique_constraint = 0
  AND ISNULL(u.user_seeks, 0) + ISNULL(u.user_scans, 0) + ISNULL(u.user_lookups, 0) = 0 AND ISNULL(u.user_updates, 0) > 1000""",
    "index_cols": """SELECT OBJECT_NAME(i.object_id) AS tbl, i.name AS ix, ic.key_ordinal AS rang, COL_NAME(ic.object_id, ic.column_id) AS col
FROM sys.indexes i JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
JOIN sys.objects o ON o.object_id = i.object_id AND o.type = 'U' AND o.is_ms_shipped = 0
WHERE ic.is_included_column = 0 AND i.type IN (1, 2) AND i.name IS NOT NULL""",
    "memoire": """SELECT CAST(value_in_use AS bigint) AS mo FROM sys.configurations WHERE name = 'max server memory (MB)'""",
    "demarrage": """SELECT sqlserver_start_time AS depart FROM sys.dm_os_sys_info""",
    "pages": """SELECT COUNT(*) AS n FROM msdb.dbo.suspect_pages WHERE database_id = DB_ID() AND event_type IN (1, 2, 3)""",
}
SQL_BLOCAGES = """SELECT r.session_id AS spid, r.blocking_session_id AS par, r.wait_time / 1000 AS secondes,
       s.host_name AS poste, s.login_name AS compte, r.wait_type AS attente
FROM sys.dm_exec_requests r JOIN sys.dm_exec_sessions s ON s.session_id = r.session_id
WHERE r.blocking_session_id <> 0 ORDER BY r.wait_time DESC"""


def _droit(ex: Exception) -> str:
    t = str(ex).upper()
    if "VIEW SERVER STATE" in t or "VIEW DATABASE STATE" in t:
        return "DROIT MANQUANT : VIEW SERVER STATE"
    if "MSDB" in t or "PERMISSION" in t or "DENIED" in t or "REFUS" in t:
        return "DROIT MANQUANT : LECTURE DE MSDB" if "MSDB" in t else "DROIT MANQUANT"
    return "INDISPONIBLE"


@st.cache_data(ttl=600, show_spinner=False)
def sante_base() -> dict:
    """Toutes les mesures de santé, chacune indépendante : {clé: DataFrame} et {clé: message d'erreur}."""
    res, err = {}, {}
    for k, sql in SQL_BASE.items():
        try:
            res[k] = query(sql)
        except Exception as ex:
            err[k] = _droit(ex)
    return {"r": res, "e": err, "le": datetime.now()}


@st.cache_data(ttl=30, show_spinner=False)
def blocages_base() -> pd.DataFrame | None:
    try:
        return query(SQL_BLOCAGES)
    except Exception:
        return None


def tailles_historisees(tables: pd.DataFrame) -> dict:
    """Une photo des tailles par jour dans sonde.db ; renvoie {table: taille il y a ~7 jours (ou la plus ancienne)}."""
    try:
        jour = datetime.now().strftime("%Y-%m-%d")
        with _verrou_base, _base() as cx:
            cx.execute("CREATE TABLE IF NOT EXISTS tailles_tables (jour TEXT NOT NULL, tbl TEXT NOT NULL, mo REAL, lignes INTEGER, "
                       "PRIMARY KEY (jour, tbl))")
            if not cx.execute("SELECT 1 FROM tailles_tables WHERE jour = ? LIMIT 1", (jour,)).fetchone():
                cx.executemany("INSERT OR REPLACE INTO tailles_tables VALUES (?, ?, ?, ?)",
                               [(jour, str(r.tbl), float(r.mo or 0), int(r.lignes or 0)) for r in tables.itertuples()])
            ref = cx.execute("SELECT MAX(jour) FROM tailles_tables WHERE jour <= date(?, '-7 day')", (jour,)).fetchone()[0] \
                or cx.execute("SELECT MIN(jour) FROM tailles_tables WHERE jour < ?", (jour,)).fetchone()[0]
            if not ref:
                return {}
            return {"jour": ref, "mo": dict(cx.execute("SELECT tbl, mo FROM tailles_tables WHERE jour = ?", (ref,)).fetchall())}
    except Exception:
        return {}


def _age(d) -> tuple[str, float | None]:
    """« il y a 3 h » et l'âge en heures."""
    try:
        d = pd.to_datetime(d)
        if pd.isna(d):
            return "jamais", None
        h = (datetime.now() - d.to_pydatetime().replace(tzinfo=None)).total_seconds() / 3600
    except Exception:
        return "inconnue", None
    txt = f"il y a {max(int(h * 60), 1)} min" if h < 1 else f"il y a {int(h)} h" if h < 48 else f"il y a {int(h // 24)} j"
    return txt, h


def _mo(v) -> str:
    v = float(v or 0)
    return f"{v / 1024:.1f} Go".replace(".", ",") if v >= 1024 else f"{v:.0f} Mo"


def analyse_base() -> dict:
    """Mesures + constats prêts pour les alertes et les modules de l'onglet BASE DE DONNÉES."""
    s = sante_base()
    r, er = s["r"], s["e"]
    a = {"r": r, "e": er, "le": s["le"], "constats": []}
    c = a["constats"]                       # (type, gravité, titre, détail, id)
    srv = r.get("serveur")
    srv = srv.iloc[0] if srv is not None and len(srv) else None
    a["express"] = bool(srv is not None and int(srv["moteur"] or 0) == 4)
    a["serveur"] = srv
    bd = r.get("base")
    bd = bd.iloc[0] if bd is not None and len(bd) else None
    a["base"] = bd
    # sauvegardes
    sv = r.get("sauvegardes")
    a["sauv"] = {}
    if sv is not None:
        for g in ("D", "I", "L"):
            x = sv[sv["genre"] == g]
            a["sauv"][g] = x.iloc[0] if len(x) else None
        full = a["sauv"]["D"]
        txt, h = _age(full["fin"]) if full is not None else ("jamais (60 derniers jours)", None)
        if h is None or h > REG["sauv_h"]:
            c.append(("sauvegarde", "crit", "Pas de sauvegarde complète récente", f"dernière : {txt}", "sauvegarde"))
        fulls = sv[sv["genre"] == "D"]
        if len(fulls) >= 2 and float(fulls.iloc[0]["mo"] or 0) < 0.8 * float(fulls.iloc[1]["mo"] or 0):
            c.append(("sauv_taille", "warn", "Sauvegarde plus petite que la précédente",
                      f"{_mo(fulls.iloc[0]['mo'])} contre {_mo(fulls.iloc[1]['mo'])}", f"sauv_taille:{fulls.iloc[0]['fin']}"))
        if bd is not None and str(bd["recuperation"]).upper() == "FULL":
            lg = a["sauv"]["L"]
            ltxt, lh = _age(lg["fin"]) if lg is not None else ("jamais", None)
            if lh is None or lh > 24:
                c.append(("journal", "warn", "Journal non sauvegardé (mode complet)", f"dernière sauvegarde du journal : {ltxt}", "journal"))
    # maintenance
    tc = r.get("taches")
    if a["express"]:
        c.append(("maintenance", "warn", "Aucune tâche de maintenance planifiée",
                  "SQL Server Express : pas d’Agent SQL, donc aucun plan de maintenance automatique", "maintenance"))
    elif tc is not None:
        if not len(tc[tc["active"] == 1]):
            c.append(("maintenance", "warn", "Aucune tâche de maintenance planifiée", "aucune tâche active dans l’Agent SQL", "maintenance"))
        for t in tc[(tc["active"] == 1) & (tc["resultat"] == 0)].itertuples():
            c.append(("tache_echec", "crit", "Tâche de maintenance en échec", f"{t.tache} · dernier passage en erreur",
                      f"tache_echec:{t.tache}:{t.jour}"))
    if srv is not None:
        ctxt, ch = _age(srv["checkdb"])
        a["checkdb"] = ctxt
        if ch is None or ch > REG["checkdb_j"] * 24:
            c.append(("checkdb", "warn", "Vérification d’intégrité trop ancienne", f"dernier DBCC CHECKDB réussi : {ctxt}", "checkdb"))
    stt = r.get("stats")
    if stt is not None and len(stt):
        c.append(("stats", "info", "Statistiques périmées", f"{len(stt)} statistiques ont plus de 20 % de lignes modifiées "
                  f"(ex. {stt.iloc[0]['tbl']})", "stats"))
    # espace
    fi = r.get("fichiers")
    if fi is not None and len(fi):
        donnees = float(fi[fi["genre"] == "ROWS"]["mo"].sum())
        journal = fi[fi["genre"] == "LOG"]
        a["donnees_mo"] = donnees
        if a["express"]:
            p = donnees / 10240 * 100
            a["express_pct"] = p
            if p >= REG["express_pct"]:
                c.append(("express", "crit", "Base proche de la limite SQL Express", f"{_mo(donnees)} sur 10 Go ({p:.0f} %)", "express"))
        for j in journal.itertuples():
            pu = (j.utilise or 0) / max(j.mo or 1, 1) * 100
            if (j.mo or 0) > max(donnees, 1) or (pu >= 80 and (j.mo or 0) > 100):
                c.append(("ldf", "warn", "Journal trop gros ou presque plein",
                          f"{j.fichier} : {_mo(j.mo)} ({pu:.0f} % utilisé) pour {_mo(donnees)} de données", f"ldf:{j.fichier}"))
        for f in fi.itertuples():
            if int(f.en_pourcent or 0) == 1 or (int(f.croissance or 0) and f.croissance / 128 < 64):
                pas = f"{int(f.croissance)} %" if int(f.en_pourcent or 0) else _mo(f.croissance / 128)
                c.append(("croissance", "info", "Croissance automatique mal réglée", f"{f.fichier} grandit par pas de {pas}", f"croissance:{f.fichier}"))
    vo = r.get("volumes")
    if vo is not None:
        for v in vo.itertuples():
            pu = 100 - (v.libre or 0) / max(v.total or 1, 1) * 100
            if pu >= REG["disque_pct"]:
                c.append(("disque", "crit", "Disque presque plein", f"{v.volume} : {_mo(v.libre)} libres ({pu:.0f} % utilisé)", f"disque:{v.volume}"))
    # tables
    tb = r.get("tables")
    a["evol"] = {}
    if tb is not None and len(tb):
        tb = tb.copy()
        tb["mo"] = pd.to_numeric(tb["mo"], errors="coerce").fillna(0)
        tb["lignes"] = pd.to_numeric(tb["lignes"], errors="coerce").fillna(0)
        r["tables"] = tb
        h = tailles_historisees(tb)
        if h:
            a["evol"] = h
            for t in tb.itertuples():
                avant = h["mo"].get(t.tbl)
                if avant and t.mo >= 100 and t.mo >= 1.5 * avant:
                    c.append(("table_croit", "warn", "Table qui grossit anormalement",
                              f"{t.tbl} : {_mo(avant)} → {_mo(t.mo)} depuis le {h['jour'][8:10]}/{h['jour'][5:7]}", f"table_croit:{t.tbl}"))
        sans = tb[pd.to_numeric(tb["cle"], errors="coerce").fillna(1) == 0]
        a["sans_pk"] = sans.sort_values("mo", ascending=False)
        if len(sans):
            c.append(("sans_pk", "info", "Tables sans clé primaire", f"{len(sans)} tables, dont {', '.join(a['sans_pk']['tbl'].head(3))}", "sans_pk"))
    # index
    mi = r.get("index_manquants")
    if mi is not None and len(mi):
        forts = mi[(pd.to_numeric(mi["util"], errors="coerce") >= 100) & (pd.to_numeric(mi["gain"], errors="coerce") >= 50)]
        if len(forts):
            c.append(("index_manquant", "warn", "Index manquants à fort impact",
                      f"{len(forts)} index recommandés, dont {forts.iloc[0]['tbl']} ({forts.iloc[0]['egal'] or forts.iloc[0]['ineg']})", "index_manquant"))
    iu = r.get("index_inutiles")
    if iu is not None and len(iu):
        c.append(("index_inutile", "info", "Index jamais utilisés", f"{len(iu)} index mis à jour sans jamais servir", "index_inutile"))
    icol = r.get("index_cols")
    a["doublons"] = []
    if icol is not None and len(icol):
        cles = icol.sort_values("rang").groupby(["tbl", "ix"])["col"].apply(lambda s: ",".join(map(str, s))).reset_index()
        for (t, k), g in cles.groupby(["tbl", "col"]):
            if len(g) > 1:
                a["doublons"].append((t, list(g["ix"]), k))
        if a["doublons"]:
            d0 = a["doublons"][0]
            c.append(("index_double", "info", "Index en double", f"{len(a['doublons'])} cas, dont {d0[0]} : {' = '.join(d0[1])}", "index_double"))
    # configuration et santé
    if bd is not None:
        if int(bd["auto_shrink"] or 0):
            c.append(("options", "warn", "Option de base risquée", "réduction automatique (AUTO_SHRINK) activée", "options:shrink"))
        if int(bd["auto_close"] or 0):
            c.append(("options", "warn", "Option de base risquée", "fermeture automatique (AUTO_CLOSE) activée", "options:close"))
        if str(bd["verif_pages"]).upper() != "CHECKSUM":
            c.append(("options", "warn", "Option de base risquée", f"vérification des pages en {bd['verif_pages']} au lieu de CHECKSUM", "options:verif"))
    me = r.get("memoire")
    if me is not None and len(me) and int(me.iloc[0]["mo"] or 0) >= 2147483647:
        c.append(("memoire", "info", "Mémoire SQL Server non limitée", "max server memory est resté à sa valeur par défaut", "memoire"))
    pg = r.get("pages")
    if pg is not None and len(pg) and int(pg.iloc[0]["n"] or 0):
        c.append(("pages", "crit", "Pages corrompues signalées", f"{int(pg.iloc[0]['n'])} page(s) dans msdb.dbo.suspect_pages", "pages"))
    bl = blocages_base()
    a["blocages"] = bl
    if bl is not None:
        for b in bl[pd.to_numeric(bl["secondes"], errors="coerce").fillna(0) >= REG["bloc_s"]].itertuples():
            c.append(("blocage", "crit", "Blocage entre sessions", f"SPID {b.spid} ({b.poste or '?'}) attend SPID {b.par} depuis {int(b.secondes)} s",
                      f"blocage:{b.spid}:{b.par}"))
    return a


def _pt(etat: str) -> str:
    col = {"ok": "#3FD08A", "warn": "#E8B54A", "crit": WA, "na": "#5A6573"}[etat]
    return f'<span style="flex:none;width:8px;height:8px;border-radius:50%;background:{col}"></span>'


def _ligne_b(etat: str, lib: str, val: str, sous: str = "") -> str:
    return (f'<div style="display:flex;align-items:center;gap:10px;padding:7px 0;border-top:1px solid var(--m-ln, {LN})">{_pt(etat)}'
            f'<span style="flex:1;min-width:0;font-family:{FB};font-size:14px;font-weight:700;color:var(--m-tx, {TX})">{e(lib)}'
            + (f'<br><span style="font-weight:500;font-size:12.5px;color:var(--m-mu, {MU})">{e(sous)}</span>' if sous else "")
            + f'</span><span style="font-family:{FB};font-size:13.5px;color:var(--m-mu, {MU});text-align:right">{e(val)}</span></div>')


def _barre_b(frac: float, col: str) -> str:
    return (f'<span style="display:block;height:6px;background:rgba(255,255,255,.07);margin-top:4px">'
            f'<span style="display:block;height:100%;width:{max(min(frac, 1), .01) * 100:.1f}%;background:{col}"></span></span>')


def modules_base(a: dict | None) -> tuple[dict, dict]:
    """Modules 18 à 23 (onglet BASE DE DONNÉES) et leurs résumés."""
    mods, res = {}, {}
    if a is None:
        for k, n, t in (("m18", "18", "SAUVEGARDES"), ("m19", "19", "ESPACE ET FICHIERS"), ("m20", "20", "MAINTENANCE"),
                        ("m21", "21", "PLUS GROSSES TABLES"), ("m22", "22", "INDEX"), ("m23", "23", "CONFIGURATION ET SANTÉ")):
            mods[k] = panel(head(n, t, "") + empty("MESURES INDISPONIBLES"))
            res[k] = ("—", t, "", False)
        return mods, res
    r, er = a["r"], a["e"]
    lab = lambda t: f'<span style="{MICRO};font-size:9px">{t}</span>'
    nbc = lambda types: sum(1 for x in a["constats"] if x[0] in types)
    # 18 · sauvegardes
    if "sauvegardes" in er:
        corps = empty(er["sauvegardes"])
        res["m18"] = ("—", "DERNIÈRE SAUVEGARDE", "", False)
    else:
        lignes = []
        for g, nom in (("D", "Complète"), ("I", "Différentielle"), ("L", "Journal")):
            x = a["sauv"].get(g)
            if x is None:
                if g == "L" and a["base"] is not None and str(a["base"]["recuperation"]).upper() != "FULL":
                    lignes.append(_ligne_b("na", nom, "inutile", "mode de récupération simple"))
                else:
                    lignes.append(_ligne_b("crit" if g == "D" else "na", nom, "aucune", "60 derniers jours"))
                continue
            txt, h = _age(x["fin"])
            lim = REG["sauv_h"] if g == "D" else 24 * 8 if g == "I" else 24
            lignes.append(_ligne_b("ok" if h is not None and h <= lim else "warn" if g != "D" else "crit", nom, txt,
                                   f"{pd.to_datetime(x['fin']):%d/%m %H:%M} · {_mo(x['mo'])} · {str(x['destination'] or '')[-46:]}"))
        rec = str(a["base"]["recuperation"]) if a["base"] is not None else "?"
        full = a["sauv"].get("D")
        txt, h = _age(full["fin"]) if full is not None else ("jamais", None)
        gros = f'<div style="font-family:{FH};font-size:26px;font-weight:700;color:{WA if h is None or h > REG["sauv_h"] else "var(--m-tx, " + TX + ")"};margin:6px 0 4px">{e(txt.upper())}</div>'
        corps = (f'<div style="margin-top:8px">{lab("DERNIÈRE SAUVEGARDE COMPLÈTE")}{gros}{lab("MODE DE RÉCUPÉRATION · " + rec)}</div>'
                 f'<div class="sd-scroll" style="margin-top:6px">{"".join(lignes)}</div>')
        res["m18"] = (txt.replace("il y a ", "").upper(), "DERNIÈRE SAUVEGARDE", rec, h is None or h > REG["sauv_h"])
    mods["m18"] = panel(head("18", "SAUVEGARDES", "") + corps, "", 1.45, alert=nbc(("sauvegarde",)) > 0)
    # 19 · espace et fichiers
    fi = r.get("fichiers")
    if fi is None:
        corps = empty(er.get("fichiers", "INDISPONIBLE"))
        res["m19"] = ("—", "TAILLE DE LA BASE", "", False)
    else:
        blocs = []
        if a["express"]:
            p = a.get("express_pct", 0)
            col = WA if p >= REG["express_pct"] else "#E8B54A" if p >= 60 else AC
            blocs.append(f'<div style="padding:8px 0">{lab("LIMITE SQL EXPRESS · 10 GO")}'
                         f'<div style="display:flex;justify-content:space-between;font-family:{FB};font-size:14px;color:var(--m-tx, {TX});margin-top:4px">'
                         f'<b>{_mo(a.get("donnees_mo", 0))}</b><span>{p:.0f} %</span></div>{_barre_b(p / 100, col)}</div>')
        for f in fi.itertuples():
            pu = (f.utilise or 0) / max(f.mo or 1, 1)
            pas = f"+{int(f.croissance)} %" if int(f.en_pourcent or 0) else (f"+{_mo(f.croissance / 128)}" if int(f.croissance or 0) else "fixe")
            blocs.append(f'<div style="padding:8px 0;border-top:1px solid var(--m-ln, {LN})">'
                         f'<div style="display:flex;justify-content:space-between;gap:10px;font-family:{FB};font-size:14px;color:var(--m-tx, {TX})">'
                         f'<b>{e(f.fichier)} <span style="font-weight:500;color:var(--m-mu, {MU})">· {"données" if f.genre == "ROWS" else "journal"}</span></b>'
                         f'<span>{_mo(f.utilise)} / {_mo(f.mo)} · croissance {pas}</span></div>'
                         f'{_barre_b(pu, "#6FA8DC" if f.genre == "LOG" else AC)}'
                         f'<div style="font-family:{FB};font-size:12px;color:var(--m-mu, {MU});margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{e(f.chemin)}</div></div>')
        vo = r.get("volumes")
        if vo is not None:
            for v in vo.itertuples():
                pu = 1 - (v.libre or 0) / max(v.total or 1, 1)
                blocs.append(f'<div style="padding:8px 0;border-top:1px solid var(--m-ln, {LN})">'
                             f'<div style="display:flex;justify-content:space-between;font-family:{FB};font-size:14px;color:var(--m-tx, {TX})">'
                             f'<b>Disque {e(v.volume)}</b><span>{_mo(v.libre)} libres sur {_mo(v.total)}</span></div>'
                             f'{_barre_b(pu, WA if pu * 100 >= REG["disque_pct"] else "#3FD08A")}</div>')
        else:
            blocs.append(f'<div style="padding:8px 0;border-top:1px solid var(--m-ln, {LN})">{lab("ESPACE DISQUE · " + er.get("volumes", "INDISPONIBLE"))}</div>')
        corps = f'<div class="sd-scroll" style="margin-top:6px">{"".join(blocs)}</div>'
        res["m19"] = (_mo(a.get("donnees_mo", 0)), "TAILLE DES DONNÉES", "SQL EXPRESS" if a["express"] else "", nbc(("express", "disque")) > 0)
    mods["m19"] = panel(head("19", "ESPACE ET FICHIERS", "") + corps, "", 1.5, alert=nbc(("express", "disque")) > 0)
    # 20 · maintenance
    srv = a["serveur"]
    lignes = []
    if srv is not None:
        lignes.append(_ligne_b("warn" if a["express"] else "ok", "Édition", str(srv["edition"]).replace(" (64-bit)", ""), f"version {srv['version']}"))
    tc = r.get("taches")
    if a["express"]:
        lignes.append(_ligne_b("warn", "Tâches planifiées", "aucune", "pas d’Agent SQL en édition Express"))
    elif tc is None:
        lignes.append(_ligne_b("na", "Tâches planifiées", er.get("taches", "indisponible").lower()))
    else:
        act = tc[tc["active"] == 1]
        ko = act[act["resultat"] == 0]
        lignes.append(_ligne_b("crit" if len(ko) else "ok" if len(act) else "warn", "Tâches planifiées",
                               f"{len(act)} active(s)", f"{len(ko)} en échec" + (f" : {', '.join(ko['tache'].head(2))}" if len(ko) else "")))
    if srv is not None:
        ctxt, ch = _age(srv["checkdb"])
        lignes.append(_ligne_b("ok" if ch is not None and ch <= REG["checkdb_j"] * 24 else "warn", "Vérification d’intégrité", ctxt, "dernier DBCC CHECKDB réussi"))
    stt = r.get("stats")
    if stt is None:
        lignes.append(_ligne_b("na", "Statistiques", er.get("stats", "indisponible").lower()))
    else:
        lignes.append(_ligne_b("ok" if not len(stt) else "warn", "Statistiques périmées", f"{len(stt)}",
                               ", ".join(f"{t}" for t in stt["tbl"].drop_duplicates().head(4)) or "toutes à jour"))
    res["m20"] = (f"{nbc(('maintenance', 'tache_echec', 'checkdb', 'stats'))}", "POINTS DE MAINTENANCE", "", nbc(("tache_echec",)) > 0)
    mods["m20"] = panel(head("20", "MAINTENANCE", "") + f'<div class="sd-scroll" style="margin-top:6px">{"".join(lignes)}</div>', "", 1.55)
    # 21 · plus grosses tables
    tb = r.get("tables")
    if tb is None:
        corps = empty(er.get("tables", "INDISPONIBLE"))
        res["m21"] = ("—", "TABLES", "", False)
    else:
        top = tb.sort_values("mo", ascending=False).head(15)
        mx = max(float(top["mo"].max() or 1), 1)
        av = a["evol"].get("mo", {}) if a["evol"] else {}
        g = "grid-template-columns:minmax(0,1.3fr) minmax(0,2fr) 70px 90px 70px"
        ent = (f'<div style="display:grid;{g};gap:10px;padding:0 0 6px">' + "".join(lab(x) for x in ("TABLE", "", "TAILLE", "LIGNES", "7 J")) + '</div>')
        lignes = []
        for t in top.itertuples():
            p = av.get(t.tbl)
            evo = (f'+{(t.mo - p) / p * 100:.0f} %' if p and t.mo > p * 1.005 else "=" if p else "—")
            ce = WA if p and t.mo >= 1.5 * p and t.mo >= 100 else "var(--m-mu, " + MU + ")"
            lignes.append(f'<div style="display:grid;{g};gap:10px;align-items:center;padding:6px 0;border-top:1px solid var(--m-ln, {LN})">'
                          f'<b style="font-family:{FB};font-size:14px;color:var(--m-tx, {TX});overflow:hidden;text-overflow:ellipsis">{e(t.tbl)}</b>'
                          f'{_barre_b(t.mo / mx, AC)}<span style="font-family:{FB};font-size:13.5px;color:var(--m-tx, {TX});text-align:right">{_mo(t.mo)}</span>'
                          f'<span style="font-family:{FB};font-size:13px;color:var(--m-mu, {MU});text-align:right">{f"{int(t.lignes):,}".replace(",", " ")}</span>'
                          + f'<span style="font-family:{FB};font-size:13px;color:{ce};text-align:right">{evo}</span></div>')
        corps = f'<div style="margin-top:8px">{ent}</div><div class="sd-scroll">{"".join(lignes)}</div>'
        res["m21"] = (_mo(top.iloc[0]["mo"]) if len(top) else "—", "PLUS GROSSE TABLE", str(top.iloc[0]["tbl"]) if len(top) else "", False)
    mods["m21"] = panel(head("21", "PLUS GROSSES TABLES", "") + corps, "", 1.6)
    # 22 · index
    mi, iu = r.get("index_manquants"), r.get("index_inutiles")
    cpt = lambda v, l, c: (f'<div style="flex:1;min-width:0;background:rgba(255,255,255,.04);padding:8px 12px;border-top:2px solid {c}">{lab(l)}'
                           f'<div style="font-family:{FH};font-size:22px;font-weight:700;color:var(--m-tx, {TX})">{v}</div></div>')
    nb = lambda df: "—" if df is None else f"{len(df)}"
    sp = a.get("sans_pk")
    n_dbl = f"{len(a['doublons'])}"
    compteurs = (f'<div style="display:flex;gap:8px;margin-top:10px">{cpt(nb(mi), "MANQUANTS", WA)}{cpt(nb(iu), "INUTILISÉS", "#E8B54A")}'
                 f'{cpt(n_dbl, "EN DOUBLE", "#6FA8DC")}{cpt(nb(sp), "TABLES SANS CLÉ", MU)}</div>')
    if mi is None:
        liste = f'<div style="margin-top:8px">{lab("INDEX MANQUANTS · " + er.get("index_manquants", "INDISPONIBLE"))}</div>'
    elif not len(mi):
        liste = f'<div style="margin-top:10px">{lab("SQL SERVER NE RECOMMANDE AUCUN INDEX")}</div>'
    else:
        it = []
        for x in mi.itertuples():
            cols = ", ".join(str(c) for c in (x.egal, x.ineg) if isinstance(c, str) and c)
            it.append(f'<div style="display:flex;gap:12px;align-items:center;padding:7px 0;border-top:1px solid var(--m-ln, {LN})">'
                      f'<div style="flex:1;min-width:0"><b style="font-family:{FB};font-size:14px;color:var(--m-tx, {TX})">{e(x.tbl)}</b> '
                      f'<code style="font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:{AC};background:none">{e(cols)}</code>'
                      + (f'<div style="font-family:{FB};font-size:12px;color:var(--m-mu, {MU});overflow:hidden;text-overflow:ellipsis;white-space:nowrap">inclure : {e(x.incl)}</div>' if x.incl else "")
                      + f'</div><span style="font-family:{FB};font-size:13px;color:var(--m-mu, {MU});white-space:nowrap">{int(x.util)} usages · gain {float(x.gain):.0f} %</span></div>')
        liste = f'<div style="margin-top:10px">{lab("INDEX RECOMMANDÉS PAR SQL SERVER")}</div><div class="sd-scroll" style="margin-top:4px">{"".join(it)}</div>'
    res["m22"] = (nb(mi), "INDEX MANQUANTS", "", nbc(("index_manquant",)) > 0)
    mods["m22"] = panel(head("22", "INDEX", "") + compteurs + liste, "", 1.65)
    # 23 · configuration et santé
    bd = a["base"]
    lignes = []
    if bd is not None:
        lignes.append(_ligne_b("warn" if int(bd["auto_shrink"] or 0) else "ok", "Réduction automatique", "activée" if int(bd["auto_shrink"] or 0) else "désactivée"))
        lignes.append(_ligne_b("warn" if int(bd["auto_close"] or 0) else "ok", "Fermeture automatique", "activée" if int(bd["auto_close"] or 0) else "désactivée"))
        lignes.append(_ligne_b("ok" if str(bd["verif_pages"]).upper() == "CHECKSUM" else "warn", "Vérification des pages", str(bd["verif_pages"])))
        lignes.append(_ligne_b("ok", "Niveau de compatibilité", str(bd["compat"])))
    me = r.get("memoire")
    if me is not None and len(me):
        v = int(me.iloc[0]["mo"] or 0)
        lignes.append(_ligne_b("warn" if v >= 2147483647 else "ok", "Mémoire maximale", "non limitée" if v >= 2147483647 else _mo(v)))
    pg = r.get("pages")
    lignes.append(_ligne_b("na", "Pages corrompues", er.get("pages", "?").lower()) if pg is None else
                  _ligne_b("crit" if int(pg.iloc[0]["n"] or 0) else "ok", "Pages corrompues", str(int(pg.iloc[0]["n"] or 0))))
    bl = a["blocages"]
    lignes.append(_ligne_b("na", "Blocages en cours", "droit manquant") if bl is None else
                  _ligne_b("crit" if nbc(("blocage",)) else "warn" if len(bl) else "ok", "Blocages en cours", str(len(bl)),
                           f"SPID {bl.iloc[0]['spid']} attend SPID {bl.iloc[0]['par']} depuis {int(bl.iloc[0]['secondes'])} s" if len(bl) else ""))
    dm = r.get("demarrage")
    if dm is not None and len(dm):
        lignes.append(_ligne_b("na", "SQL Server démarré", _age(dm.iloc[0]["depart"])[0], "les statistiques d’usage des index repartent de zéro à chaque démarrage"))
    n_pb = nbc(("options", "memoire", "pages", "blocage"))
    res["m23"] = (f"{n_pb}", "POINTS DE CONFIGURATION", "", nbc(("pages", "blocage")) > 0)
    mods["m23"] = panel(head("23", "CONFIGURATION ET SANTÉ", "") + f'<div class="sd-scroll" style="margin-top:6px">{"".join(lignes)}</div>', "", 1.7,
                        alert=nbc(("pages", "blocage")) > 0)
    return mods, res


@st.cache_data(ttl=300, show_spinner=False)
def get_niveaux(sql_ctl: str, sql_u: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    return query(sql_ctl), query(sql_u)



# ---- ALERTES (proposition 04) : détectées à partir des sessions et des verrous ; état « vue / résolue » par utilisateur
NIV_ALERTE = {"crit": ("CRITIQUE", WA), "warn": ("ATTENTION", "#E8B54A"), "info": ("INFO", "#6FA8DC")}


def alertes_fraudes() -> list[dict]:
    """Alertes de l'onglet FRAUDES, sur les derniers jours (réglage fr_jours) : tickets supprimés ou vidés,
    montants baissés après coup, utilisateurs qui annulent beaucoup, ventes sous le prix d'achat, prix forcés."""
    out = []
    lim = pd.Timestamp.now().normalize() - pd.Timedelta(days=max(1, REG.get("fr_jours", 7)) - 1)
    eur = lambda v: f"{float(v):,.2f}".replace(",", " ").replace(".", ",") + " €"
    try:
        fr = get_fraudes()
        an = fr["annul"]
        for (jn, pc), g in an.groupby(["journal", "piece"], sort=False):
            g = g.reset_index(drop=True)
            if pd.to_datetime(g["dernier"].iloc[0]) < lim:
                continue
            mt = g["montant"].fillna(0).astype(float)
            i_an = int(g.index[g["annule"] == 1][0]) if (g["annule"] == 1).any() else len(g)
            ancien, nouveau = float(mt.iloc[:i_an].sum()), float(mt.sum())
            ann = g[g["annule"] == 1]
            qui = str(ann["utilisateur"].iloc[-1] or "?") if len(ann) else "?"
            quand = f"le {pd.to_datetime(g['dernier'].iloc[0]):%d/%m}"
            doc = f"{jn} {pc}"
            if int(g["ticket_absent"].iloc[0]):
                out.append(dict(id=f"fr_suppr:{doc}", niv="crit", titre="Ticket supprimé après encaissement",
                                detail=f"{doc} · {eur(ancien)} encaissés · {qui}", quand=quand))
            elif abs(nouveau) < 0.005 and abs(ancien) >= 0.005:
                out.append(dict(id=f"fr_vide:{doc}", niv="crit", titre="Plus rien n’est encaissé sur ce ticket",
                                detail=f"{doc} · {eur(ancien)} → 0,00 € · {qui}", quand=quand))
            elif ancien - nouveau >= max(0.005, REG.get("fr_baisse", 1)):
                out.append(dict(id=f"fr_baisse:{doc}", niv="warn", titre="Montant encaissé baissé après coup",
                                detail=f"{doc} · {eur(ancien)} → {eur(nouveau)} (−{eur(ancien - nouveau)}) · {qui}", quand=quand))
        us = fr["users"]
        if len(us):
            moy = float(us["annulations"].sum()) / max(1.0, float(us["paiements"].sum()))
            for r in us.itertuples():
                t = int(r.annulations) / max(1, int(r.paiements))
                if int(r.annulations) >= REG.get("fr_annul_min", 3) and t > max(2 * moy, 0.02):
                    out.append(dict(id=f"fr_annul:{str(r.utilisateur).upper()}", niv="warn", titre="Utilisateur qui annule beaucoup de paiements",
                                    detail=f"{r.utilisateur} · {int(r.annulations)} annulations sur {int(r.paiements)} ({t * 100:.0f} %, moyenne {moy * 100:.0f} %)",
                                    quand="30 derniers jours"))
    except Exception:
        pass
    try:
        lp = get_prix()["lignes"]
        lp = lp[pd.to_datetime(lp["date_p"]) >= lim]
        for (jn, pc), g in lp.groupby(["journal", "piece"], sort=False):
            doc = f"{jn} {pc}"
            qui = str(g["utilisateur"].iloc[0] or "?")
            quand = f"le {pd.to_datetime(g['date_p'].iloc[0]):%d/%m}"
            sp = g[g["sous_pra"] == 1]
            if len(sp):
                perte = float(((sp["pra"] - sp["pu_net"]) * sp["q"]).sum())
                out.append(dict(id=f"fr_achat:{doc}", niv="warn", titre="Vente sous le prix d’achat",
                                detail=f"{doc} · {len(sp)} ligne(s) · perte {eur(perte)} · {qui}", quand=quand))
            elif int(g["force_pu"].sum()):
                out.append(dict(id=f"fr_force:{doc}", niv="info", titre="Prix forcé à la main",
                                detail=f"{doc} · {int(g['force_pu'].sum())} ligne(s) · {qui}", quand=quand))
    except Exception:
        pass
    return out


def calcul_alertes() -> list[dict]:
    """Liste des alertes actives : [{id, niv, titre, detail, quand}], de la plus grave à la moins grave."""
    out = []
    try:
        sess = get_sessions()
    except Exception:
        sess = pd.DataFrame()
    try:
        locks = get_locks()
    except Exception:
        locks = pd.DataFrame()
    if len(sess):
        fant = sess["Statut"].astype(str).str.startswith(("Fant", "SPID"))
        anon = sess["Utilisateur"].fillna("").astype(str).str.strip().str.upper().isin(["", "NOT LOGGED IN", "NAN", "NONE"])
        vrais = sess[~fant & ~anon]
        # même utilisateur connecté plusieurs fois
        for nom, g in vrais.groupby(vrais["Utilisateur"].astype(str).str.strip()):
            if len(g) >= 2:
                postes = sorted({str(m).strip().upper() for m in g["Machine"].fillna("?")})
                if len(postes) >= 2:     # même compte sur plusieurs postes : identifiant partagé ?
                    out.append(dict(id=f"postes:{nom.upper()}", niv="crit", titre=f"Même utilisateur sur {len(postes)} postes",
                                    detail=f"{nom} · {' + '.join(postes)}", quand=f"depuis {g['Durée'].iloc[-1]}"))
                else:
                    out.append(dict(id=f"double:{nom.upper()}", niv="warn", titre=f"Utilisateur connecté {len(g)} fois",
                                    detail=f"{nom} · même poste {postes[0]}", quand=f"depuis {g['Durée'].iloc[-1]}"))
        # licences presque toutes utilisées (sessions identifiées et non fantômes)
        lic = max(REG["licences"], 1)
        if len(vrais) * 100 >= REG["seuil_licences"] * lic:
            out.append(dict(id="licences", niv="warn", titre="Licences presque toutes utilisées",
                            detail=f"{len(vrais)} sessions pour {lic} licences ({len(vrais) * 100 // lic} %)", quand="maintenant"))
        # connexion hors des heures habituelles (ou le week-end)
        dd = pd.to_datetime(vrais["Connecte_depuis"], errors="coerce")
        for r, d in zip(vrais.itertuples(), dd):
            if pd.isna(d):
                continue
            if d.weekday() >= 5 or not (REG["heure_debut"] <= d.hour < REG["heure_fin"]):
                quand = ("le week-end" if d.weekday() >= 5 else f"à {d:%H:%M}")
                out.append(dict(id=f"horaire:{r.Utilisateur}:{r.Machine}:{d:%Y%m%d%H%M}", niv="info", titre="Connexion hors des heures habituelles",
                                detail=f"{r.Utilisateur} · {r.Machine} · {d:%d/%m %H:%M}", quand=f"connecté {quand}"))
        # sessions fantômes
        for r in sess[fant].itertuples():
            out.append(dict(id=f"fantome:{r.SPID}:{r.Machine}", niv="warn", titre="Session fantôme",
                            detail=f"SPID {r.SPID} · {r.Machine or 'poste inconnu'} · {r.Statut}", quand=f"depuis {r.Durée}"))
        # postes avec une autre version que la majorité
        ver = vrais["Version"].fillna("").astype(str).str.strip()
        if ver.ne("").any():
            maj = ver[ver != ""].mode().iloc[0]
            for r in vrais[(ver != "") & (ver != maj)].itertuples():
                out.append(dict(id=f"version:{r.Machine}:{r.Version}", niv="info", titre="Version différente",
                                detail=f"{r.Machine} en {r.Version} ({maj} ailleurs)", quand="poste connecté"))
    if len(locks):
        # document bloqué par une session en veille
        if len(sess):
            veille = {int(r.SPID): r for r in sess.itertuples() if bool(r.Inactif) and not str(r.Statut).startswith(("Fant", "SPID"))
                      and pd.notna(r.SPID)}
            for r in locks[locks["Orphelin"] != 1].itertuples():
                try:
                    sv = veille.get(int(r.SPID))
                except (TypeError, ValueError):
                    sv = None
                if sv is not None:
                    doc = f"{getattr(r, 'Journal', '') or ''} {getattr(r, 'Numero', '') or ''}".strip() or str(r.Document)
                    out.append(dict(id=f"veille:{r.Document}", niv="crit", titre="Document bloqué par une session en veille",
                                    detail=f"{doc} · {r.Utilisateur} · {r.Machine}", quand=f"session depuis {sv.Durée}"))
        # beaucoup de documents bloqués par la même personne
        for nom, g in locks[locks["Orphelin"] != 1].groupby(locks["Utilisateur"].fillna("?").astype(str).str.strip()):
            if len(g) >= REG["docs_max"]:
                out.append(dict(id=f"nbdocs:{nom.upper()}", niv="warn", titre=f"{len(g)} documents bloqués par la même personne",
                                detail=f"{nom} · {', '.join(sorted({str(m) for m in g['Machine'].fillna('?')}))}", quand="en ce moment"))
        # verrous sans session : document bloqué par une session qui n'existe plus
        for r in locks[locks["Orphelin"] == 1].itertuples():
            doc = f"{getattr(r, 'Journal', '') or ''} {getattr(r, 'Numero', '') or ''}".strip() or str(r.Document)
            out.append(dict(id=f"orphelin:{r.Document}", niv="crit", titre="Document bloqué sans session",
                            detail=f"{doc} · SPID {r.SPID}", quand="verrou orphelin"))
    try:   # base de données
        for typ, niv, titre, detail, ident in analyse_base()["constats"]:
            if typ not in TYPES_ALERTES:      # seules les alertes base de données retenues (1, 4, 8, 10, 12, 20)
                continue
            out.append(dict(id=ident if ident.split(":")[0] == typ else f"{typ}:{ident}", niv=niv, titre=titre, detail=detail, quand="base de données"))
    except Exception:
        pass
    if DROITS_U["onglets"].get("documents"):
        out += alertes_fraudes()
    actifs = REG.get("actives", {})
    out = [a for a in out if actifs.get(a["id"].split(":")[0], True)]
    if st.query_params.get("demo_alertes"):   # adresse …/?demo_alertes=1 : deux alertes d'exemple pour voir l'affichage
        out += [dict(id="demo:double", niv="crit", titre="Utilisateur connecté 2 fois (exemple)",
                     detail="SOPHIE MARTIN · CAISSE-01 + PC-COMPTA", quand="depuis 3 min"),
                dict(id="demo:fantome", niv="warn", titre="Session fantôme (exemple)", detail="SPID 57 · aucun processus SQL",
                     quand="depuis 12 min")]
    ordre = {"crit": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda a: ordre[a["niv"]])


REG = lire_reglages_alertes()
ALERTES = calcul_alertes()
historiser_alertes(ALERTES)
ETATS_ALERTES = lire_etats_alertes(st.session_state["utilisateur"])
n_alertes = sum(1 for a in ALERTES if ETATS_ALERTES.get(a["id"]) != "resolue")

# onglets selon les droits du compte (TABLEAU DE BORD toujours présent : il porte aussi le moteur de disposition)
_ong = [("vue", "TABLEAU DE BORD")] + [(c, l) for c, l in ONGLETS_DROITS if DROITS_U["onglets"].get(c)]
# onglet ouvert au démarrage (choisi une fois par connexion) : SESSIONS tant que le tableau de bord est vide, sinon TABLEAU DE BORD.
# Il est donné à st.tabs dès le premier affichage : le tableau de bord vide n'apparaît jamais, même un instant, après l'animation.
if not st.session_state.get("focus_demarrage"):
    st.session_state["focus_demarrage"] = True
    _, _masq0, *_ = lire_dispo(UTIL)
    _vide = not [m for m in MODULES_VUE if m not in _masq0]
    st.session_state["onglet_depart"] = "SESSIONS" if _vide and any(c == "sessions" for c, _ in _ong) else None
_dep = st.session_state.get("onglet_depart")
_dep = _dep if _dep in [l for _, l in _ong] else None
ONG = dict(zip([c for c, _ in _ong], st.tabs([l for _, l in _ong], default=_dep)))
tab_vue = ONG["vue"]
FOCUS_SESSIONS = False     # (ancien basculement par script, remplacé par default= ci-dessus)
tab_alertes = ONG.get("alertes") or st.container(key="onglet_interdit_alertes")
if "alertes" not in ONG:
    show('<style>.st-key-onglet_interdit_alertes { display:none !important; }</style>')


def title(num: str, label: str, right: str = ""):
    """Bandeau de section : plus affiché (les onglets ne montrent que des modules)."""
    return
    show(f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin:14px 0 4px;'
            f'padding-bottom:8px;border-bottom:1px solid {RL}">'
            f'<h2 style="margin:0;font-family:{FH};font-size:15px;font-weight:700;letter-spacing:.14em;color:{HX}">'
            f'<span style="display:inline-flex;align-items:center;gap:10px">{chevrons(22, HX, HA, 10)}'
            f'<span style="color:{HA}">{num}</span> {label}</span></h2>'
            f'<span style="font-family:{FB};font-size:11px;font-weight:600;letter-spacing:.22em;color:{HM}">{e(right)}</span></div>')


def tiles(items):
    """Petites tuiles chiffrées HUD : [(libellé, valeur, alerte), …]."""
    show('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:8px 0 12px">'
            + "".join(panel(f'<span style="{MICRO};font-size:11px">{e(l)}</span>'
                            f'<span style="font-family:{FH};font-size:30px;font-weight:700;line-height:1.1;'
                            f'color:{WA if a else TX}">{e(v)}</span>', "padding:14px 18px")
                      for l, v, a in items) + '</div>')


def search(df: pd.DataFrame, key: str) -> pd.DataFrame:
    q = st.text_input("Rechercher", key=key, placeholder="Nom, machine, IP, document…")
    if q:
        mask = df.astype(str).apply(lambda c: c.str.contains(q, case=False, na=False, regex=False)).any(axis=1)
        df = df[mask]
    return df


def csv(df: pd.DataFrame, name: str, key: str):
    st.download_button("EXPORTER CSV", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       file_name=f"{name}_{datetime.now():%Y%m%d_%H%M}.csv", mime="text/csv", key=key)


def pick(df: pd.DataFrame, cols) -> pd.DataFrame:
    return df[[c for c in cols if c in df.columns]]


SESSION_COLS = ["Statut", "Utilisateur", "Code", "Machine", "IP", "Connecte_depuis", "Durée",
                "Compta", "Gescom", "SPID", "Version", "Machine2", "IDTY"]
SESSION_CFG = {
    "Connecte_depuis": st.column_config.DatetimeColumn("Connecté depuis", format="DD/MM/YYYY HH:mm"),
    "Compta": st.column_config.CheckboxColumn("Compta"),
    "Gescom": st.column_config.CheckboxColumn("Gescom"),
}

def barre_dispo(onglet: str):
    """Bouton TERMINÉ du mode disposition, un par onglet (clés distinctes)."""
    u = st.session_state["utilisateur"]
    sfx = "" if onglet == "tdb" else f"_{onglet}"
    # plus de barre DISPOSITION (CENTRÉ / ÉTENDU / DÉFAUT) : un petit bouton TERMINÉ en haut à droite,
    # et à sa gauche « PAR DÉFAUT » qui remet toute la disposition de l'utilisateur à celle de l'installation (2 clics)
    with st.container(key=f"bandeau_dispo{sfx}"):
        st.button("✓ TERMINÉ", key=f"btn_dispo_fin{sfx}", on_click=lambda: st.session_state.update(mode_dispo=False, confirmer_defaut=False))
        conf = st.session_state.get("confirmer_defaut", False)
        if st.button("✓ CONFIRMER LA RÉINITIALISATION" if conf else "↺ POSITIONS PAR DÉFAUT", key=f"btn_dispo_defaut{sfx}",
                     help="Remet les modules de tous les onglets à leur place d'origine (le tableau de bord redevient vide)"):
            if not conf:
                st.session_state["confirmer_defaut"] = True
            else:
                st.session_state["confirmer_defaut"] = False
                ecrire_dispo(u, None)                    # plus de disposition propre à l'utilisateur : celle par défaut s'applique
                st.session_state["dispo_v"] = st.session_state.get("dispo_v", 0) + 1   # repart d'un composant neuf
            st.rerun()


# ---- 01 vue d'ensemble
with tab_vue:
    UTIL = st.session_state["utilisateur"]
    if PRE:
        barre_dispo("tdb")

    # pas de rafraîchissement automatique pendant la réorganisation (il interromprait un glisser-déposer)
    @st.fragment(run_every=None if edit else refresh)
    def vue():
        try:
            n_users = int(chrono("profils", lambda: query(f"SELECT COUNT(*) AS n FROM {U}", _cle="profils")).iloc[0, 0])
            sess, locks = chrono("sessions", get_sessions), chrono("locks", get_locks)
        except Exception as ex:
            show_error(ex)
            return
        # cascade uniquement au tout premier affichage, pas à chaque rafraîchissement automatique
        ANIM["on"] = not st.session_state.get("intro_jouee", False) and not edit
        ordre, masques, couleurs, largeurs, hauteurs = lire_dispo(UTIL)
        positions = lire_pos(UTIL)
        cats = lire_cats(UTIL)
        # composant toujours présent : il mesure les modules (hauteur en cases, vue réduite) et, en mode disposition,
        # gère le glisser-déposer, l'étirement, l'œil et la couleur
        nouveau = _disposition(edit=edit, key=f"dispo_composant_{st.session_state.get('dispo_v', 0)}", default=None)
        # les changements de disposition arrivent en un seul lot, envoyé par le composant en quittant le mode disposition
        # (pas d'envoi pendant l'édition : chaque envoi relancerait la page). Un lot n'est appliqué qu'une fois.
        # module 14 : clic VUE / OK / NOUVELLE / ROUVRIR sur une carte d'alerte
        # (clics rapides : le composant envoie la file des actions récentes ; chaque action n'est appliquée qu'une fois, dans l'ordre)
        if isinstance(nouveau, dict) and isinstance(nouveau.get("alertes"), list) and nouveau.get("n") != st.session_state.get("alerte_clic_n") \
                and DROITS_U["actions"]["traiter"]:
            st.session_state["alerte_clic_n"] = nouveau.get("n")
            faits = st.session_state.setdefault("alertes_faites", [])
            a_faire = [x for x in nouveau["alertes"] if isinstance(x, dict) and x.get("alerte") and x.get("n") not in faits]
            if a_faire:
                actives = [a["id"] for a in calcul_alertes()]
                for x in a_faire:
                    ecrire_etat_alerte(st.session_state["utilisateur"], str(x["alerte"]),
                                       {"vue": "vue", "resolue": "resolue"}.get(x.get("etat")), actives)
                    faits.append(x.get("n"))
                del faits[:-300]
                st.rerun()
        # module 16 : règle d'accès / contrôles restreints
        if isinstance(nouveau, dict) and nouveau.get("nivopt") and nouveau.get("n") != st.session_state.get("nivopt_n"):
            st.session_state["nivopt_n"] = nouveau.get("n")
            o = nouveau["nivopt"]
            if o in ("ge", "le"):
                st.session_state["niv_ge"] = o == "ge"
            elif o in ("restr", "tous"):
                st.session_state["niv_restr"] = o == "restr"
            st.rerun()
        lots, fin_dispo = [], False
        if isinstance(nouveau, dict) and isinstance(nouveau.get("lot"), list) and nouveau.get("n") != st.session_state.get("dispo_lot_n"):
            st.session_state["dispo_lot_n"] = nouveau.get("n")
            lots = [x for x in nouveau["lot"] if isinstance(x, dict)]
            fin_dispo = bool(nouveau.get("fin"))
        for nouveau in lots:
            if nouveau.get("vue", "tdb") != "tdb":
                # disposition d'un onglet de catégorie : tailles et places propres à l'onglet, couleurs et catégories communes
                v = nouveau["vue"]
                v_larg, v_haut, v_pos = lire_vue(UTIL, v)
                n_larg = {m: int(x) for m, x in nouveau.get("largeurs", {}).items() if m in SPAN}
                n_haut = {m: int(x) for m, x in nouveau.get("hauteurs", {}).items() if m in SPAN and int(x) > 0}
                n_pos = {m: [int(x[0]), int(x[1])] for m, x in (nouveau.get("positions") or {}).items() if m in SPAN}
                if n_larg != {m: v_larg.get(m, SPAN[m]) for m in n_larg} or n_haut != {m: x for m, x in v_haut.items() if m in n_larg} or (n_pos and n_pos != v_pos):
                    ecrire_vue(UTIL, v, {**v_larg, **n_larg}, {**{m: x for m, x in v_haut.items() if m not in n_larg}, **n_haut}, n_pos or v_pos)
                n_coul = {m: t for m, t in nouveau.get("couleurs", {}).items() if m in SPAN}
                if any(couleurs.get(m, "ARDOISE") != t for m, t in n_coul.items()):
                    tout = {**couleurs, **n_coul}
                    ecrire_dispo(UTIL, ordre, masques, {m: t for m, t in tout.items() if t != "ARDOISE"}, largeurs, hauteurs)
                    ordre, masques, couleurs, largeurs, hauteurs = lire_dispo(UTIL)
                n_cats = nouveau.get("categories")
                if isinstance(n_cats, dict) and n_cats:
                    n_cats = {m: [c for c in x if c in dict(CATEGORIES)] for m, x in n_cats.items() if m in SPAN}
                    if any(sorted(n_cats.get(m, [])) != sorted(cats.get(m, [])) for m in n_cats):
                        ecrire_cats(UTIL, {**cats, **n_cats})
                        cats = lire_cats(UTIL)
                # « TABLEAU DE BORD » coché / décoché dans le menu d'un onglet : le module est affiché / masqué sur le tableau de bord
                tdb_vus = nouveau.get("tdb")
                if isinstance(tdb_vus, dict):
                    n_masq = set(masques)
                    for m, vu in tdb_vus.items():
                        if m in SPAN:
                            (n_masq.discard if vu else n_masq.add)(m)
                    if n_masq != set(masques):
                        ecrire_dispo(UTIL, ordre, sorted(n_masq), {m: t for m, t in couleurs.items() if t != "ARDOISE"}, largeurs, hauteurs)
                        ordre, masques, couleurs, largeurs, hauteurs = lire_dispo(UTIL)
            else:
                if True:
                    n_coul = {m: t for m, t in nouveau.get("couleurs", {}).items() if t != "ARDOISE"}
                    n_larg = {m: int(v) for m, v in nouveau.get("largeurs", {}).items() if m in SPAN and int(v) != SPAN[m]}
                    n_haut = {m: int(v) for m, v in nouveau.get("hauteurs", {}).items() if m in SPAN and int(v) > 0}
                    if (nouveau.get("ordre") != ordre or sorted(nouveau.get("masques", [])) != sorted(masques)
                            or n_coul != {m: t for m, t in couleurs.items() if t != "ARDOISE"}
                            or n_larg != {m: v for m, v in largeurs.items() if v != SPAN[m]} or n_haut != hauteurs):
                        ecrire_dispo(UTIL, nouveau.get("ordre") or ordre, nouveau.get("masques", []), n_coul, n_larg, n_haut)
                        ordre, masques, couleurs, largeurs, hauteurs = lire_dispo(UTIL)
                    n_pos = {m: [int(v[0]), int(v[1])] for m, v in (nouveau.get("positions") or {}).items() if m in SPAN}
                    if n_pos and n_pos != positions:
                        ecrire_pos(UTIL, n_pos)
                        positions = lire_pos(UTIL)
                    n_cats = nouveau.get("categories")
                    if isinstance(n_cats, dict) and n_cats:
                        n_cats = {m: [c for c in v if c in dict(CATEGORIES)] for m, v in n_cats.items() if m in SPAN}
                        if any(sorted(n_cats.get(m, [])) != sorted(cats.get(m, [])) for m in n_cats):
                            ecrire_cats(UTIL, {**cats, **n_cats})
                            cats = lire_cats(UTIL)
        if fin_dispo and st.session_state.get("mode_dispo"):
            # TERMINÉ : le lot et la sortie du mode arrivent ensemble → une seule relance de toute la page
            st.session_state["mode_dispo"] = False
            st.rerun(scope="app")
        # mode disposition : les modules masqués restent visibles (grisés), il faut leurs données
        plus, log_h = donnees_modules(None if PRE else set(MODULES_VUE) - set(masques), alertes=True)
        if PRE:      # les deux versions, la normale et celle de la disposition (cachée tant qu'on n'y est pas)
            normal = overview_html(sess, locks, n_users, ordre, False, masques, couleurs, largeurs, hauteurs, positions, log_h, plus, cats=cats)
            ANIM["on"] = False
            dispo = overview_html(sess, locks, n_users, ordre, True, masques, couleurs, largeurs, hauteurs, positions, log_h, plus, cats=cats)
            show(f'<div class="sd-v-n">{normal}</div><div class="sd-v-e">{dispo}</div>')
        else:
            show(overview_html(sess, locks, n_users, ordre, edit, masques, couleurs, largeurs, hauteurs, positions, log_h, plus, cats=cats))
        ANIM["on"] = False
        st.session_state["intro_jouee"] = True
        # (plus de légende « Mise à jour automatique… » sous les modules : l'heure de mise à jour est déjà dans l'en-tête)
    vue()

# ---- modules rangés dans chaque onglet (catégories choisies en mode disposition)
def modules_onglet(code: str):
    if PRE:
        barre_dispo(code)

    @st.fragment(run_every=None if edit else refresh)
    def _vue_cat():
        u = st.session_state.get("utilisateur", "")
        cats = lire_cats(u)
        choisis = [m for m in MODULES_VUE if code in cats.get(m, [])]
        if not choisis:
            return
        try:
            n_users = int(chrono("profils", lambda: query(f"SELECT COUNT(*) AS n FROM {U}")).iloc[0, 0])
            sess, locks = chrono("sessions", get_sessions), chrono("locks", get_locks)
        except Exception as ex:
            show_error(ex)
            return
        plus, log_h = donnees_modules(set(choisis))
        _, masq_tdb, couleurs, _, _ = lire_dispo(u)
        largeurs, hauteurs, positions = lire_vue(u, code)
        # 30 · alertes par catégorie : par défaut dans la zone libre à droite du module 13
        if code == "alertes" and "m30" in choisis and "m30" not in positions:
            p13 = positions.get("m13", [1, 1])
            positions = {**positions, "m30": [p13[0] + largeurs.get("m13", SPAN["m13"]), p13[1]]}
        args = (sess, locks, n_users, None)
        kw = dict(vue=code, seulement=choisis, cats=cats, masques_tdb=masq_tdb)
        if PRE:
            normal = overview_html(*args, False, [], couleurs, largeurs, hauteurs, positions, log_h, plus, **kw)
            dispo = overview_html(*args, True, [], couleurs, largeurs, hauteurs, positions, log_h, plus, **kw)
            show(f'<div class="sd-v-n">{normal}</div><div class="sd-v-e">{dispo}</div>')
        else:
            show(overview_html(*args, edit, [], couleurs, largeurs, hauteurs, positions, log_h, plus, **kw))
    _vue_cat()


# ---- 02 sessions
if "sessions" in ONG:
  with ONG["sessions"]:
    modules_onglet("sessions")

# ---- 03 documents verrouillés
if "documents" in ONG:
  with ONG["documents"]:
    modules_onglet("documents")

# ---- 04 utilisateurs : droits par module + fiche détaillée
if "utilisateurs" in ONG:
  with ONG["utilisateurs"]:
    modules_onglet("utilisateurs")

# ---- niveaux : quels utilisateurs voient / modifient quels contrôles des écrans (CTL.NIVEAU / NIVEAU2 face à USERS.NIVEAU)
# animation des modules à l'ouverture d'un onglet : script installé une fois dans la page (les onglets changent côté navigateur)
ANIM_ONGLET_CODE = r"""
(function () {
  if (window.__sdAnimOnglet7) return;
  window.__sdAnimOnglet7 = true;
  const D = document;
  const reduit = () => false;   // animations toujours jouées (même avec « animations réduites » de Windows)
  function animer(p) {
    const bloc = p.querySelector('[data-testid="stVerticalBlock"]');
    if (!bloc) return;
    const els = [];
    Array.from(bloc.children).forEach(c => {
      if (c.offsetHeight < 4) return;
      const g = c.querySelector(".sd-grid");
      if (g) { if (!g.classList.contains("sd-edit")) els.push(...g.querySelectorAll(":scope > .sd-mod:not(.sd-off)")); return; }
      if (c.querySelector("iframe") && !c.querySelector(".nv-g")) return;
      const n = c.querySelector(".nv-g");
      if (n) { els.push(...Array.from(n.children).slice(0, 24)); return; }
      els.push(c);
    });
    els.forEach((el, i) => el.animate(
      [{ opacity: 0, transform: "translateY(16px)" }, { opacity: 1, transform: "none" }],
      { duration: 460, delay: Math.min(i * 45, 650), easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" }));
  }
  // bouton de déconnexion : centré en hauteur sur le bloc « OPÉRATEUR / MAJ », quelle que soit la taille de la fenêtre
  function aligner() {
    const op = D.querySelector(".sd-hdr header > :last-child");
    if (!op) return;
    D.querySelectorAll(".st-key-btn_deco button, .st-key-btn_cpt button").forEach(b => {
      const r = op.getBoundingClientRect(), q = b.getBoundingClientRect();
      const d = Math.round((r.top + r.bottom) / 2 - (q.top + q.bottom) / 2);
      if (Math.abs(d) > 0.5) b.style.top = ((parseFloat(getComputedStyle(b).top) || 0) + d) + "px";
    });
  }
  // languette ALERTES : collée juste à gauche des modules (bord gauche du contenu de la page)
  function caleLanguette() {
    const bc = D.querySelector('[data-testid="stMainBlockContainer"]');
    if (!bc) return;
    const r = bc.getBoundingClientRect(), pl = parseFloat(getComputedStyle(bc).paddingLeft) || 0;
    const x = Math.max(0, Math.round(r.left + pl - 26 - 10));
    D.documentElement.style.setProperty("--sd-tir-left", x + "px");
    // en hauteur : au niveau du haut du premier module, puis reste à cette hauteur quand on fait défiler
    const g = Array.from(D.querySelectorAll(".sd-grid")).find(y => y.offsetParent);
    const btn = D.querySelector(".st-key-btn_dispo button");
    const repos = btn ? Math.round(btn.getBoundingClientRect().top) : 192;
    const y = g ? Math.max(Math.round(g.getBoundingClientRect().top), repos) : repos;
    D.documentElement.style.setProperty("--sd-tir-top", y + "px");
    // pastille RÉGLAGES DES ALERTES : juste sous la pastille DISPOSITION
    if (btn) {
      const q = btn.getBoundingClientRect();
      if (q.width) {
        D.documentElement.style.setProperty("--sd-pop-x", Math.round(q.left) + "px");
        D.documentElement.style.setProperty("--sd-pop-y", Math.round(q.bottom + 10) + "px");
      }
    }
  }
  setInterval(() => { aligner(); caleLanguette(); }, 200); D.addEventListener("scroll", caleLanguette, true); addEventListener("resize", () => { aligner(); caleLanguette(); });
  // module 13 : « ONGLET ALERTES → » ouvre l'onglet ALERTES
  const versAlertes = e => {
    const l = e.target.closest && e.target.closest(".sd-goto-alertes");
    if (!l || (e.type === "keydown" && e.key !== "Enter" && e.key !== " ")) return;
    if (D.documentElement.classList.contains("sd-dispo")) return;
    e.preventDefault();
    const t = Array.from(D.querySelectorAll('[role="tab"]')).find(x => x.innerText.trim().startsWith("ALERTES"));
    if (t) { t.click(); D.querySelector('[data-testid="stMain"]')?.scrollTo({ top: 0, behavior: "smooth" }); }
  };
  D.addEventListener("click", versAlertes, true); D.addEventListener("keydown", versAlertes, true);
  D.addEventListener("click", e => {
    const t = e.target.closest && e.target.closest('[role="tab"]');
    if (!t || reduit() || D.documentElement.classList.contains("sd-dispo")) return;
    setTimeout(() => {
      const id = t.getAttribute("aria-controls");
      const p = (id && D.getElementById(id)) || D.querySelector('[role="tabpanel"]:not([hidden])');
      if (p) animer(p);
    }, 20);
  }, true);
})();
"""
ANIM_ONGLET_JS = ("<script>(function(){const P=window.parent,D=P.document;if(P.__sdAnimOnglet7)return;"
                  "const s=D.createElement('script');s.textContent=" + json.dumps(ANIM_ONGLET_CODE) + ";D.head.appendChild(s);})();</script>")


TRI_NIV_CODE = r"""
(function () {
  if (window.__sdTriNiv3) return;
  window.__sdTriNiv3 = true;
  const D = document;
  const cle = (c, m) => {
    const n = c.dataset.nom || "", v = -(+c.dataset.niv || 0), k = +c.dataset.co || 0;
    return m === "nom" ? [n] : m === "co" ? [k, v, n] : [v, n];
  };
  const cmp = (a, b) => { for (let i = 0; i < a.length; i++) { if (a[i] < b[i]) return -1; if (a[i] > b[i]) return 1; } return 0; };
  const mode = () => { try { return localStorage.getItem("sd_tri_niv") || "niv"; } catch (e) { return "niv"; } };
  function trier(m, anim) {
    D.querySelectorAll(".nv-tri [data-tri]").forEach(b => b.classList.toggle("on", b.dataset.tri === m));
    D.querySelectorAll(".nv-g").forEach(g => {
      const cs = [...g.querySelectorAll(":scope > details.nv-c")];
      const tri = cs.slice().sort((a, b) => cmp(cle(a, m), cle(b, m)));
      if (tri.every((c, i) => c === cs[i])) return;
      const avant = anim ? new Map(cs.map(c => [c, c.getBoundingClientRect()])) : null;
      tri.forEach(c => g.appendChild(c));
      if (!anim) return;
      tri.forEach((c, i) => {
        const a = avant.get(c), b = c.getBoundingClientRect();
        const dx = a.left - b.left, dy = a.top - b.top;
        if (!dx && !dy) return;
        c.animate([{ transform: `translate(${dx}px,${dy}px)`, filter: "brightness(1.6)" },
                   { transform: "translate(0,0)", filter: "none" }],
                  { duration: 520, delay: Math.min(i * 14, 260), easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" });
      });
    });
  }
  function choisir(b) {
    try { localStorage.setItem("sd_tri_niv", b.dataset.tri); } catch (e) {}
    trier(b.dataset.tri, true);
  }
  // pointerdown + capture : réagit même si Streamlit redessine la barre pendant le clic
  D.addEventListener("pointerdown", ev => {
    const b = ev.target.closest && ev.target.closest(".nv-tri [data-tri]");
    if (b && ev.button === 0) { ev.preventDefault(); choisir(b); }
  }, true);
  D.addEventListener("keydown", ev => {
    const b = ev.target.closest && ev.target.closest(".nv-tri [data-tri]");
    if (b && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); choisir(b); }
  }, true);
  // après un rafraîchissement Streamlit, la grille revient dans l'ordre serveur : on réapplique sans animation
  new MutationObserver(() => { clearTimeout(window.__sdTriT); window.__sdTriT = setTimeout(() => trier(mode(), false), 60); })
    .observe(D.body, { childList: true, subtree: true });
  setInterval(() => trier(mode(), false), 1500);
  trier(mode(), false);
})();
"""
# le script vit dans la page principale (et non dans l'iframe du composant, recréée à chaque rafraîchissement)
H17_CODE = r"""
(function () {
  if (window.__sdH17b) return;
  window.__sdH17b = true;
  const D = document;
  window.__sdH17 = window.__sdH17 || { f: "tout", p: "30" };
  function appliquer() {
    const st = window.__sdH17;
    D.querySelectorAll(".h17").forEach(m => {
      m.querySelectorAll("[data-h17-f]").forEach(b => b.classList.toggle("on", b.dataset.h17F === st.f));
      m.querySelectorAll("[data-h17-p]").forEach(b => b.classList.toggle("on", b.dataset.h17P === st.p));
      m.querySelectorAll(".h17-l").forEach(l => {
        const ok = (st.f === "tout" || l.dataset.niv === st.f) && (+l.dataset.age || 0) < +st.p;
        l.classList.toggle("h17-cache", !ok);
      });
      m.querySelectorAll(".h17-v").forEach(v => { v.textContent = v.dataset["v" + st.p]; });
      m.querySelectorAll(".h17-k").forEach(k => { k.textContent = k.dataset["l" + st.p]; });
    });
  }
  function clic(ev) {
    const t = ev.target && ev.target.closest && ev.target;
    if (!t) return;
    if (ev.type === "keydown" && ev.key !== "Enter" && ev.key !== " ") return;
    const f = t.closest("[data-h17-f]"), p = t.closest("[data-h17-p]"), c = t.closest("[data-csv]");
    if (f) { window.__sdH17.f = f.dataset.h17F; appliquer(); ev.preventDefault(); }
    else if (p) { window.__sdH17.p = p.dataset.h17P; appliquer(); ev.preventDefault(); }
    else if (c && !c.closest(".sd-edit")) {
      ev.preventDefault();
      const a = D.createElement("a");
      a.href = URL.createObjectURL(new Blob(["\ufeff" + c.dataset.csv], { type: "text/csv;charset=utf-8" }));
      a.download = c.dataset.csvNom || "export.csv";
      D.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    }
  }
  D.addEventListener("click", clic, true);
  D.addEventListener("keydown", clic, true);
  new MutationObserver(() => { clearTimeout(window.__sdH17T); window.__sdH17T = setTimeout(appliquer, 60); })
    .observe(D.body, { childList: true, subtree: true });
  appliquer();
})();
"""
H17_JS = ("<script>(function(){const P=window.parent,D=P.document;if(P.__sdH17b)return;"
          "const s=D.createElement('script');s.textContent=" + json.dumps(H17_CODE) + ";D.head.appendChild(s);})();</script>")
TRI_NIV_JS = ("<script>(function(){const P=window.parent,D=P.document;if(P.__sdTriNiv3)return;"
              "const s=D.createElement('script');s.textContent=" + json.dumps(TRI_NIV_CODE) + ";D.head.appendChild(s);})();</script>")


# ---- onglet ALERTES : trois colonnes Nouvelles / Vues / Résolues
def carte_alerte(a: dict) -> str:
    lib, col = NIV_ALERTE[a["niv"]]
    return (f'<div class="sd-alc" style="background:{SF};border-left:3px solid {col};padding:10px 12px;display:flex;flex-direction:column;gap:3px;margin-top:8px">'
            f'<div style="display:flex;justify-content:space-between;gap:8px"><span style="{MICRO};font-size:9px;color:{col}">{lib}</span>'
            f'<span style="font-family:{FB};font-size:12px;color:{MU}">{e(a["quand"])}</span></div>'
            f'<b style="font-family:{FB};font-size:16px;color:{TX}">{e(a["titre"])}</b>'
            f'<span style="font-family:{FB};font-size:13px;color:{MU}">{e(a["detail"])}</span></div>')


with tab_alertes:
    title("07", "ALERTES", f"{S} · {D}")
    u = st.session_state["utilisateur"]
    # types d'alertes (proposition 03) : tableau par catégorie, case à cocher et réglage sur la ligne ;
    # ouvert depuis une pastille ronde placée sous la pastille DISPOSITION (seulement dans cet onglet)
    show(f"""<style>
.st-key-pop_al {{ position:fixed !important; left:var(--sd-pop-x, -100px); top:var(--sd-pop-y, -100px); z-index:70; width:38px !important; }}
.st-key-pop_al button {{ width:38px !important; height:38px; min-height:38px; padding:0 !important; border:0 !important; border-radius:50% !important;
  background:{SF} url("{ICONE_REGLAGES}") center / 17px 17px no-repeat !important; box-shadow:0 0 0 1px {LN}, 0 6px 14px rgba(15,20,26,.35); }}
.st-key-pop_al button [data-testid="stMarkdownContainer"] {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }}
.st-key-pop_al button::after {{ content:"RÉGLAGES DES ALERTES"; position:absolute; right:calc(100% + 10px); top:50%;
  transform:translateY(-50%); padding:5px 9px; background:{SF}; color:{TX}; font-family:{FB}; font-size:10px; font-weight:700;
  letter-spacing:.16em; white-space:nowrap; opacity:0; pointer-events:none; transition:opacity .18s; }}
.st-key-pop_al button:hover::after {{ opacity:1; }}
.st-key-pop_al button:hover {{ box-shadow:inset 0 0 0 1px {AC}; }}
/* réglages ouverts : pastille cuivre, fond quadrillé flouté, le panneau remplace le contenu de l'onglet */
body:has(.st-key-rg_panneau) .st-key-pop_al button {{ background-color:{AC} !important;
  background-image:url("{ICONE_REGLAGES.replace('%23E08A4A', '%23FFFFFF')}") !important; }}
body:has(.st-key-rg_panneau) [data-testid="stAppViewContainer"]::before {{ filter:blur(3px); opacity:.75; }}
.st-key-rg_panneau {{ background:#181E25; border:none; border-radius:0; padding:20px 22px 22px;
  box-shadow:0 22px 54px rgba(10,14,18,.45); animation:sdrgin .3s cubic-bezier(.2,.7,.2,1) both; }}
.st-key-rg_panneau .st-key-btn_regl_fin button {{ background:{AC} !important; border:1px solid {AC} !important; border-radius:0 !important; }}
.st-key-rg_panneau .st-key-btn_regl_fin button p {{ color:#fff !important; font-family:{FB} !important; letter-spacing:.14em; }}
.st-key-rg_panneau .st-key-btn_regl_fin button:hover {{ filter:brightness(1.08); }}
@keyframes sdrgin {{ from {{ opacity:0; transform:translateY(10px); }} to {{ opacity:1; transform:none; }} }}
{".st-key-pop_al { display:none !important; }" if edit else ""}
</style>""")
    def _bascule_reglages():
        st.session_state["reglages_alertes_ouverts"] = not st.session_state.get("reglages_alertes_ouverts", False)
    if DROITS_U["actions"]["reglages"]:
        st.container(key="pop_al").button("Réglages des alertes", key="btn_regl_al", on_click=_bascule_reglages)
    reglages_ouverts = st.session_state.get("reglages_alertes_ouverts", False) and not edit and DROITS_U["actions"]["reglages"]
    panneau = st.container(key="rg_panneau") if reglages_ouverts else None
    if panneau is not None:
      with panneau:
        h1, h2 = st.columns([5, 1], vertical_alignment="center")
        h1.markdown(f'<div style="font-family:{FH};font-size:15px;letter-spacing:.14em;color:{TX}">TYPES D’ALERTES ET RÉGLAGES</div>', unsafe_allow_html=True)
        h2.button("✓ TERMINÉ", key="btn_regl_fin", on_click=_bascule_reglages, use_container_width=True)
        nouv = {k: v for k, v in REG.items()}
        nouv["actives"] = dict(REG["actives"])
        for cat in ("UTILISATEURS", "SESSIONS", "DOCUMENTS", "BASE") + (("FRAUDES",) if DROITS_U["onglets"].get("documents") else ()):
          with st.container(key=f"rgcat_{cat.lower()}"):
            for k, (nom, niv, c) in TYPES_ALERTES.items():
                if c != cat:
                    continue
                lib, col = NIV_ALERTE[niv]
                with st.container(key=f"rgl_{k}"):
                    c1, c2, c3, c4 = st.columns([.35, 5, 1.4, 3.4], vertical_alignment="center", gap="small")
                    nouv["actives"][k] = c1.checkbox(nom, value=REG["actives"][k], key=f"rgc_{k}", label_visibility="collapsed")
                    on = nouv["actives"][k]
                    c2.markdown(f'<span style="font-family:{FB};font-size:15px;font-weight:700;color:{TX if on else MU}">{e(nom)}</span>', unsafe_allow_html=True)
                    c3.markdown(f'<span style="{MICRO};font-size:9px;color:{col}">{lib}</span>', unsafe_allow_html=True)
                    with c4:
                        if k == "horaire":
                            x1, x2 = st.columns(2, gap="small")
                            nouv["heure_debut"] = x1.number_input("de (h)", 0, 23, REG["heure_debut"], key="rg_hdeb")
                            nouv["heure_fin"] = x2.number_input("à (h)", 1, 24, REG["heure_fin"], key="rg_hfin")
                        elif k == "licences":
                            x1, x2 = st.columns(2, gap="small")
                            nouv["seuil_licences"] = x1.number_input("seuil (%)", 10, 100, REG["seuil_licences"], step=5, key="rg_slic")
                            nouv["licences"] = x2.number_input("licences", 1, 500, REG["licences"], key="rg_nlic")
                        elif k == "sauvegarde":
                            nouv["sauv_h"] = st.number_input("plus de (heures)", 1, 720, REG["sauv_h"], key="rg_sauv")
                        elif k == "checkdb":
                            nouv["checkdb_j"] = st.number_input("plus de (jours)", 1, 365, REG["checkdb_j"], key="rg_chk")
                        elif k == "express":
                            nouv["express_pct"] = st.number_input("à partir de (%)", 10, 100, REG["express_pct"], step=5, key="rg_exp")
                        elif k == "disque":
                            nouv["disque_pct"] = st.number_input("rempli à (%)", 10, 100, REG["disque_pct"], step=5, key="rg_dsk")
                        elif k == "blocage":
                            nouv["bloc_s"] = st.number_input("plus de (secondes)", 5, 3600, REG["bloc_s"], step=5, key="rg_blc")
                        elif k == "nbdocs":
                            nouv["docs_max"] = st.number_input("à partir de (documents)", 2, 100, REG["docs_max"], key="rg_ndoc")
                        elif k == "fr_suppr":
                            nouv["fr_jours"] = st.number_input("sur les derniers (jours)", 1, 30, REG["fr_jours"], key="rg_frj")
                        elif k == "fr_baisse":
                            nouv["fr_baisse"] = st.number_input("baisse d’au moins (€)", 0, 10000, REG["fr_baisse"], key="rg_frb")
                        elif k == "fr_annul":
                            nouv["fr_annul_min"] = st.number_input("à partir de (annulations)", 1, 100, REG["fr_annul_min"], key="rg_fra")
        if nouv != REG:
            ecrire_reglages_alertes(nouv)
            st.rerun()
        show(f"""<style>
[class*="st-key-rgl_"] {{
  background:{SF}; padding:6px 12px; margin-top:0; border-top:1px solid #2B3540; }}
[class*="st-key-rgl_"]:first-child {{ margin-top:0; border-top:none; }}
[class*="st-key-rgcat_"] {{ position:relative; padding-left:28px; gap:0 !important; margin-top:-6px; }}
[class*="st-key-rgcat_"]::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:28px; background:#10151A; border-left:2px solid {AC}; }}
[class*="st-key-rgcat_"]::after {{ position:absolute; left:2px; width:26px; top:50%; transform:translateY(-50%) rotate(180deg);
  writing-mode:vertical-rl; text-align:center; font-family:{FB}; font-size:10px; font-weight:700; letter-spacing:.3em; color:{MU}; }}
.st-key-rgcat_utilisateurs::after {{ content:"UTILISATEURS"; }}
.st-key-rgcat_sessions::after {{ content:"SESSIONS"; }}
.st-key-rgcat_documents::after {{ content:"DOCUMENTS"; }}
.st-key-rgcat_base::after {{ content:"BASE DE DONNÉES"; }}
.st-key-rgcat_fraudes::after {{ content:"FRAUDES"; }}
.st-key-rgcat_utilisateurs {{ margin-top:4px; }}
[class*="st-key-rgl_"] [data-testid="stCheckbox"] label span:first-child {{ border-color:{AC} !important; }}
[class*="st-key-rgl_"] [data-testid="stNumberInput"] label p {{ font-family:{FB} !important; font-size:11px !important; color:{MU} !important; }}
[class*="st-key-rgl_"] [data-testid="stNumberInput"] input {{ background:#141A21 !important; color:{TX} !important; }}
[class*="st-key-rgl_"] [data-testid="stNumberInputContainer"], [class*="st-key-rgl_"] [data-baseweb="input"] {{ background:#141A21 !important; border-color:{LN} !important; }}
[class*="st-key-rgl_"] [data-testid="stNumberInput"] button {{ background:#141A21 !important; color:{MU} !important; }}
</style>""")
    if not reglages_ouverts:   # réglages ouverts : ils remplacent le contenu de l'onglet
        actives = [a["id"] for a in ALERTES]
        # le suivi Nouvelles / Vues / Résolues est le module 14 (et les autres modules rangés dans la catégorie ALERTES)
        modules_onglet("alertes")

if "base" in ONG:
  with ONG["base"]:
    modules_onglet("base")

if "auditing" in ONG:
  with ONG["auditing"]:
    modules_onglet("auditing")

# (plus de bande « SONDE · ZONE RESTREINTE » en bas de page)
show(statut_html(DRIVER))

# tiroir ALERTES (proposition 04) : languette rouge au bord gauche, s'ouvre au clic ; nouvelles et vues, les plus graves en haut
a_voir = [a for a in ALERTES if ETATS_ALERTES.get(a["id"]) != "resolue"]
if n_alertes and "alertes" in ONG:   # pastille rouge avec le nombre d'alertes non résolues sur l'onglet ALERTES (6e onglet) ; style en fin de page pour ne rien décaler
    show(f'<style>[data-testid="stTabs"] [role="tablist"] > [role="tab"]:nth-child({list(ONG).index("alertes") + 1}) p::after {{ content:"{n_alertes}"; margin-left:7px; '
         f'padding:1px 6px; border-radius:9px; background:{WA}; color:#FFFFFF; font-size:10px; letter-spacing:0; }}</style>')
if a_voir and not edit and "alertes" in ONG:
    show(f"""<style>
.sd-tiroir > summary {{ list-style:none; position:fixed; left:var(--sd-tir-left, 0px); top:var(--sd-tir-top, 192px); z-index:900; width:26px; height:118px; cursor:pointer;
  background:{WA}; display:flex; align-items:center; justify-content:center; box-shadow:4px 6px 16px rgba(15,20,26,.3);
  transition:left .3s cubic-bezier(.2,.7,.2,1); overflow:hidden; }}
/* pulsation (proposition 05) : un reflet blanc balaie la languette de haut en bas, un point blanc clignote en haut */
.sd-tiroir > summary::before {{ content:""; position:absolute; left:0; right:0; height:40%; top:-40%;
  background:linear-gradient(transparent, rgba(255,255,255,.45), transparent); animation:sdbal 2.2s ease-in-out infinite; pointer-events:none; }}
.sd-tiroir > summary::after {{ content:""; position:absolute; top:6px; left:50%; width:6px; height:6px; margin-left:-3px; border-radius:50%;
  background:#FFFFFF; animation:sdpt 1.1s ease-in-out infinite; }}
.sd-tiroir[open] > summary::before, .sd-tiroir[open] > summary::after {{ animation:none; opacity:0; }}
@keyframes sdbal {{ 0% {{ top:-40%; }} 60%, 100% {{ top:110%; }} }}
@keyframes sdpt {{ 0%, 100% {{ opacity:1; }} 50% {{ opacity:.2; }} }}
.sd-tiroir > summary::-webkit-details-marker {{ display:none; }}
.sd-tiroir > summary span {{ writing-mode:vertical-rl; transform:rotate(180deg); font-family:{FB}; font-size:11px; font-weight:700;
  letter-spacing:.18em; color:#FFFFFF; white-space:nowrap; }}
.sd-tiroir > summary:hover {{ filter:brightness(1.08); }}
.sd-tiroir[open] > summary {{ left:300px; }}
.sd-tiroir .sd-tir-pan {{ position:fixed; left:0; top:0; bottom:0; width:300px; z-index:899; background:{SF}; overflow-y:auto;
  padding:150px 14px 20px; box-shadow:10px 0 30px rgba(15,20,26,.35); animation:sdtir .3s cubic-bezier(.2,.7,.2,1) both; }}
@keyframes sdtir {{ from {{ transform:translateX(-100%); }} to {{ transform:none; }} }}
.sd-tir-pan > div {{ background:#273140 !important; }}
</style>
<details class="sd-tiroir"><summary title="Alertes"><span>ALERTES {len(a_voir)}</span></summary>
<div class="sd-tir-pan"><div style="display:flex;justify-content:space-between;align-items:center;background:transparent !important;
  font-family:{FH};font-size:12px;letter-spacing:.16em;color:{TX}"><span>ALERTES · {len(a_voir)}</span>
  <span style="font-family:{FB};font-size:12px;color:{MU};letter-spacing:0">détail dans l’onglet ALERTES</span></div>
{"".join(carte_alerte(a) for a in a_voir)}</div></details>""")

# script d’animation des modules au changement d’onglet (iframe invisible)
components.html(ANIM_ONGLET_JS, height=0)
if FOCUS_SESSIONS:   # tableau de bord vide : ouvrir l'onglet SESSIONS dès que les onglets sont affichés
    components.html("""<script>
(function () {
  const D = window.parent.document; let n = 0;
  const go = () => {
    const t = Array.from(D.querySelectorAll('[data-testid="stTabs"] [role="tab"]')).find(x => x.innerText.trim().toUpperCase().startsWith("SESSIONS"));
    if (t) { if (t.getAttribute("aria-selected") !== "true") t.click(); return; }
    if (++n < 100) setTimeout(go, 150);
  };
  go();
})();
</script>""", height=0)
components.html(TRI_NIV_JS, height=0)
components.html(H17_JS, height=0)
