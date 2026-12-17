// Положить в: src/game/server/entities/portal.h
#ifndef GAME_SERVER_ENTITIES_PORTAL_H
#define GAME_SERVER_ENTITIES_PORTAL_H

#include <game/server/entity.h>

class CPortal : public CEntity
{
public:
	static const int RADIUS = 24;

	CPortal(CGameWorld *pGameWorld, int Owner, int Slot, vec2 Pos);

	// Ставит портал в слот Slot (0 или 1) для игрока Owner.
	// Старый портал этого игрока в этом слоте заменяется.
	static void Place(CGameWorld *pGameWorld, int Owner, int Slot, vec2 Pos);

	void Reset() override;
	void Tick() override;
	void Snap(int SnappingClient) override;

private:
	CPortal *FindPair();

	int m_Owner;
	int m_Slot;
	bool m_Dead;
	// true, если игрок "вооружён" на телепорт (вышел из радиуса после прошлого прыжка)
	bool m_aArmed[MAX_CLIENTS];
};

#endif
