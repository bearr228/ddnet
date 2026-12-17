#!/usr/bin/env python3
"""Применяет портальный мод к исходникам DDNet.

Использование:
    python3 apply_portal.py /путь/к/папке/ddnet

Скрипт кладёт portal.h/portal.cpp, правит нужные файлы (с резервными копиями
*.bak) и сам подбирает имена, которые отличаются между версиями DDNet
(GetCid/GetCID, m_ClientId/m_ClientID и т.д.).
"""
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def die(msg):
    print("ОШИБКА: " + msg)
    print("Уже изменённые файлы имеют резервные копии *.bak рядом с оригиналами.")
    sys.exit(1)


def read(p):
    return p.read_text(encoding="utf-8")


def write(p, s):
    bak = p.with_name(p.name + ".bak")
    if not bak.exists():
        shutil.copy2(p, bak)
    p.write_text(s, encoding="utf-8")


def need(p):
    if not p.exists():
        die("не найден файл " + str(p))
    return p


def insert_after_line_containing(s, idx, text):
    eol = s.find("\n", idx)
    if eol == -1:
        eol = len(s) - 1
    return s[: eol + 1] + text + s[eol + 1:]


def insert_after_public(s, classname, text, what):
    m = re.search(r"^class\s+" + classname + r"\b(?![^\n]*;)", s, re.M)
    if not m:
        die("не нашёл класс %s в %s" % (classname, what))
    idx = s.find("public:", m.end())
    if idx == -1:
        die("не нашёл public: в классе %s (%s)" % (classname, what))
    return insert_after_line_containing(s, idx, text)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    root = Path(sys.argv[1]).resolve()
    srv = root / "src" / "game" / "server"
    ent = srv / "entities"

    cmake = need(root / "CMakeLists.txt")
    gameworld_h = need(srv / "gameworld.h")
    player_h = need(srv / "player.h")
    entity_h = need(srv / "entity.h")
    char_h = need(ent / "character.h")
    char_cpp = need(ent / "character.cpp")
    # ddracechat.h в разных версиях DDNet лежит в разных местах
    chat_h = srv / "ddracechat.h"
    if not chat_h.exists():
        chat_h = root / "src" / "game" / "ddracechat.h"
    need(chat_h)
    chat_cpp = need(srv / "ddracechat.cpp")
    engine_server_h = need(root / "src" / "engine" / "server.h")

    if (ent / "portal.cpp").exists() and "m_PortalMode" in read(player_h):
        print("Мод уже применён, делать нечего.")
        return

    # ---------- определяем имена в этой версии DDNet ----------
    ph = read(player_h)
    cid = "GetCid" if "GetCid" in ph else "GetCID"

    cc = read(chat_cpp)
    m = re.search(r"pResult->m_(ClientI[dD])", cc)
    if not m:
        die("не смог определить имя поля m_ClientId/m_ClientID в ddracechat.cpp")
    client_field = m.group(1)
    check_fn = "CheckClient" + client_field[-2:]

    id_expr = "GetId()" if "GetId()" in read(entity_h) else "m_ID"
    new_snap_api = "SnapNewItem<" in read(engine_server_h)

    print("Определено: %s, m_%s, %s, id=%s, шаблонный SnapNewItem=%s"
          % (cid, client_field, check_fn, id_expr, new_snap_api))

    # ---------- 1. новые файлы ----------
    shutil.copy2(HERE / "portal.h", ent / "portal.h")

    pc = read(HERE / "portal.cpp")
    snap_new = "Server()->SnapNewItem<CNetObj_Pickup>(GetId())"
    if not new_snap_api:
        pc = pc.replace(
            snap_new,
            "(CNetObj_Pickup *)Server()->SnapNewItem(NETOBJTYPE_PICKUP, %s, sizeof(CNetObj_Pickup))" % id_expr,
        )
    pc = pc.replace("GetId()", id_expr)
    pc = pc.replace("GetCid()", cid + "()")
    (ent / "portal.cpp").write_text(pc, encoding="utf-8")
    print("+ entities/portal.h, entities/portal.cpp")

    # ---------- 2. CMakeLists.txt ----------
    s = read(cmake)
    if "entities/portal.cpp" not in s:
        out, done = [], 0
        for line in s.split("\n"):
            out.append(line)
            if "entities/pickup.cpp" in line or "entities/pickup.h" in line:
                out.append(line.replace("pickup", "portal"))
                done += 1
        if done == 0:
            die("в CMakeLists.txt не нашёл строки entities/pickup.cpp для вставки")
        write(cmake, "\n".join(out))
    print("+ CMakeLists.txt")

    # ---------- 3. gameworld.h ----------
    s = read(gameworld_h)
    if "ENTTYPE_PORTAL" not in s:
        m = re.search(r"^(\s*)NUM_ENTTYPES", s, re.M)
        if not m:
            die("в gameworld.h не нашёл NUM_ENTTYPES")
        s = s[: m.start()] + m.group(1) + "ENTTYPE_PORTAL,\n" + s[m.start():]
        write(gameworld_h, s)
    print("+ gameworld.h")

    # ---------- 4. player.h ----------
    if "m_PortalMode" not in ph:
        ph = insert_after_public(ph, "CPlayer", "\tbool m_PortalMode = false;\n", "player.h")
        write(player_h, ph)
    print("+ player.h")

    # ---------- 5. character.h ----------
    s = read(char_h)
    if "FirePortal" not in s:
        s = insert_after_public(
            s, "CCharacter",
            "\tvoid FirePortal(vec2 Direction);\n\tint m_NextPortalSlot = 0;\n",
            "character.h",
        )
        write(char_h, s)
    print("+ character.h")

    # ---------- 6. character.cpp ----------
    s = read(char_cpp)
    if "FirePortal" not in s:
        # include
        lines = s.split("\n")
        last_inc = -1
        for i, line in enumerate(lines[:80]):
            if line.startswith("#include"):
                last_inc = i
        if last_inc == -1:
            die("не нашёл #include в character.cpp")
        lines.insert(last_inc + 1, '#include "portal.h"')
        s = "\n".join(lines)

        # перехват выстрела лазеркой
        f = s.find("void CCharacter::FireWeapon()")
        if f == -1:
            die("не нашёл CCharacter::FireWeapon() в character.cpp")
        c = s.find("case WEAPON_LASER:", f)
        if c == -1:
            die("не нашёл case WEAPON_LASER: внутри FireWeapon")
        b = s.find("{", c)
        if b == -1 or b - c > 80:
            die("не нашёл открывающую { после case WEAPON_LASER:")
        hook = (
            "\t\t\tif(m_pPlayer->m_PortalMode)\n"
            "\t\t\t{\n"
            "\t\t\t\tFirePortal(Direction);\n"
            "\t\t\t\tGameServer()->CreateSound(m_Pos, SOUND_LASER_FIRE, TeamMask());\n"
            "\t\t\t\tbreak;\n"
            "\t\t\t}\n"
        )
        s = insert_after_line_containing(s, b, hook)

        s = s.rstrip("\n") + (
            "\n\n"
            "void CCharacter::FirePortal(vec2 Direction)\n"
            "{\n"
            "\tconst float Reach = 1000.0f;\n"
            "\tvec2 To = m_Pos + Direction * Reach;\n"
            "\tvec2 Hit, BeforeHit;\n"
            "\tif(!Collision()->IntersectLine(m_Pos, To, &Hit, &BeforeHit))\n"
            "\t\treturn; // выстрел в пустоту\n"
            "\n"
            "\tCPortal::Place(GameWorld(), m_pPlayer->%s(), m_NextPortalSlot, BeforeHit);\n"
            "\tm_NextPortalSlot ^= 1;\n"
            "}\n" % cid
        )
        write(char_cpp, s)
    print("+ character.cpp")

    # ---------- 7. команда /portal ----------
    s = read(chat_h)
    if "ConPortal" not in s:
        m = re.search(r"^(CHAT_COMMAND|CONSOLE_COMMAND)\(", s, re.M)
        if not m:
            die("не нашёл строк CHAT_COMMAND/CONSOLE_COMMAND в ddracechat.h")
        macro = m.group(1)
        line = (
            '%s("portal", "", CFGFLAG_CHAT | CFGFLAG_SERVER, ConPortal, this, '
            '"Portal laser mode")\n' % macro
        )
        s = insert_after_line_containing(s, m.start(), line)
        write(chat_h, s)

    if "ConPortal" not in cc:
        cc = cc.rstrip("\n") + (
            "\n\n"
            "void CGameContext::ConPortal(IConsole::IResult *pResult, void *pUserData)\n"
            "{\n"
            "\tCGameContext *pSelf = (CGameContext *)pUserData;\n"
            "\tint ClientId = pResult->m_%(field)s;\n"
            "\tif(!%(check)s(ClientId))\n"
            "\t\treturn;\n"
            "\n"
            "\tCPlayer *pPlayer = pSelf->m_apPlayers[ClientId];\n"
            "\tCCharacter *pChr = pPlayer ? pPlayer->GetCharacter() : nullptr;\n"
            "\tif(!pChr)\n"
            "\t\treturn;\n"
            "\n"
            "\tpPlayer->m_PortalMode = !pPlayer->m_PortalMode;\n"
            "\tif(pPlayer->m_PortalMode)\n"
            "\t{\n"
            "\t\tpChr->GiveWeapon(WEAPON_LASER, false, 6);\n"
            "\t\tpSelf->SendChatTarget(ClientId, \"Portal mode ON: the laser places portals.\");\n"
            "\t}\n"
            "\telse\n"
            "\t{\n"
            "\t\tpSelf->SendChatTarget(ClientId, \"Portal mode OFF.\");\n"
            "\t}\n"
            "}\n" % {"field": client_field, "check": check_fn}
        )
        write(chat_cpp, cc)
    print("+ ddracechat.h, ddracechat.cpp")

    print("\nГотово. Теперь сборка:")
    print("  cd %s" % root)
    print("  cmake -B build -DCMAKE_BUILD_TYPE=Release")
    print("  cmake --build build -t DDNet-Server")
    print('  ./build/DDNet-Server "sv_register 0"')
    print("В игре: connect localhost, в чате /portal")


if __name__ == "__main__":
    main()
