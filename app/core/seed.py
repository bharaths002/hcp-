"""
One-time seed data: the mock rep (no auth in this scope) + a few sample HCPs
so there's something real to resolve against once the agent/API exist.

Run with:  python -m app.core.seed
"""
import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import HCP, Rep

SAMPLE_HCPS = [
    {"name": "Dr. Anitha Sharma", "specialty": "Oncology", "hospital_affiliation": "Apollo Hospitals", "city": "Chennai"},
    {"name": "Dr. Rakesh Iyer", "specialty": "Cardiology", "hospital_affiliation": "Fortis Malar", "city": "Chennai"},
    {"name": "Dr. Meera Nair", "specialty": "Endocrinology", "hospital_affiliation": "MIOT International", "city": "Chennai"},
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        existing_rep = await session.scalar(select(Rep).where(Rep.id == settings.MOCK_REP_ID))
        if not existing_rep:
            session.add(Rep(
                id=settings.MOCK_REP_ID,
                name=settings.MOCK_REP_NAME,
                email="rahul.menon@example-pharma.com",
                region="Tamil Nadu",
            ))
            print(f"Seeded mock rep: {settings.MOCK_REP_NAME}")
        else:
            print("Mock rep already exists, skipping.")

        existing_hcps = (await session.scalars(select(HCP))).all()
        if not existing_hcps:
            for hcp_data in SAMPLE_HCPS:
                session.add(HCP(**hcp_data))
            print(f"Seeded {len(SAMPLE_HCPS)} sample HCPs.")
        else:
            print(f"HCPs already exist ({len(existing_hcps)} found), skipping.")

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed())