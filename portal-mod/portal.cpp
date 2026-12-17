// Положить в: src/game/server/entities/portal.cpp
#include "portal.h"

#include "character.h"

#include <engine/server.h>
#include <engine/shared/protocol.h>
#include <game/generated/protocol.h>
#include <game/server/gamecontext.h>
#include <game/server/player.h>

CPortal::CPortal(CGameWorld *pGameWorld, int Owner, int Slot, vec2 Pos) :
	CEntity(pGameWorld, CGameWorld::ENTTYPE_PORTAL, Pos, RADIUS)
{
	m_Owner = Owner;
	m_Slot = Slot;
	m_Dead = false;
	for(bool &Armed : m_aArmed)
		Armed = true;
	GameWorld()->InsertEntity(this);
}

void CPortal::Place(CGameWorld *pGameWorld, int Owner, int Slot, vec2 Pos)
{
	// убрать старый портал владельца в этом слоте
	for(CPortal *pPortal = (CPortal *)pGameWorld->FindFirst(CGameWorld::ENTTYPE_PORTAL); pPortal; pPortal = (CPortal *)pPortal->TypeNext())
	{
		if(!pPortal->m_Dead && pPortal->m_Owner == Owner && pPortal->m_Slot == Slot)
		{
			pPortal->m_Dead = true;
			pGameWorld->DestroyEntity(pPortal);
		}
	}
	new CPortal(pGameWorld, Owner, Slot, Pos);
}

void CPortal::Reset()
{
	m_Dead = true;
	GameWorld()->DestroyEntity(this);
}

CPortal *CPortal::FindPair()
{
	for(CPortal *pPortal = (CPortal *)GameWorld()->FindFirst(CGameWorld::ENTTYPE_PORTAL); pPortal; pPortal = (CPortal *)pPortal->TypeNext())
	{
		if(pPortal != this && !pPortal->m_Dead && pPortal->m_Owner == m_Owner && pPortal->m_Slot != m_Slot)
			return pPortal;
	}
	return nullptr;
}

void CPortal::Tick()
{
	// Порталы живут, пока жив их владелец
	if(!GameServer()->GetPlayerChar(m_Owner))
	{
		Reset();
		return;
	}

	CPortal *pPair = FindPair();
	if(!pPair)
		return;

	CEntity *apEnts[MAX_CLIENTS];
	int Num = GameWorld()->FindEntities(m_Pos, (float)RADIUS, apEnts, MAX_CLIENTS, CGameWorld::ENTTYPE_CHARACTER);

	bool aInside[MAX_CLIENTS] = {};
	for(int i = 0; i < Num; i++)
	{
		CCharacter *pChr = (CCharacter *)apEnts[i];
		if(!pChr->IsAlive() || !pChr->GetPlayer())
			continue;
		int Cid = pChr->GetPlayer()->GetCid();
		aInside[Cid] = true;

		if(!m_aArmed[Cid])
			continue;

		// телепорт: сохраняем скорость, сбрасываем хук
		pChr->SetPosition(pPair->m_Pos);
		pChr->Core()->m_HookState = HOOK_RETRACTED;
		pChr->Core()->m_HookedPlayer = -1;
		pPair->m_aArmed[Cid] = false;
		GameServer()->CreateSound(pPair->m_Pos, SOUND_PLAYER_SPAWN, pChr->TeamMask());
	}

	// игрок вышел из радиуса -> портал снова готов
	for(int Cid = 0; Cid < MAX_CLIENTS; Cid++)
	{
		if(!aInside[Cid])
			m_aArmed[Cid] = true;
	}
}

void CPortal::Snap(int SnappingClient)
{
	if(NetworkClipped(SnappingClient))
		return;

	// Рисуем портал как пикап: щит (слот 0) и сердце (слот 1)
	CNetObj_Pickup *pPickup = Server()->SnapNewItem<CNetObj_Pickup>(GetId());
	if(!pPickup)
		return;

	pPickup->m_X = round_to_int(m_Pos.x);
	pPickup->m_Y = round_to_int(m_Pos.y);
	pPickup->m_Type = m_Slot == 0 ? POWERUP_ARMOR : POWERUP_HEALTH;
	pPickup->m_Subtype = 0;
}
