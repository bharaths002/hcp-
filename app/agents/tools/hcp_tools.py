
from langchain_core.tools import tool
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import HCP


@tool
async def find_hcp(name_query: str) -> list[dict]:
    """
    Search for a Healthcare Professional (HCP) by name.

    Args:
        name_query: The HCP's name as typed by the rep, e.g. "Dr. Sharma" or
            "Anitha". Partial and case-insensitive matches are supported.

    Returns:
        A list of matching HCPs, each with id, name, specialty, and
        hospital_affiliation. Empty list if no match. If more than one match
        is returned, the caller (agent) should ask the rep to pick one rather
        than assuming.
    """
    cleaned = name_query.replace("Dr.", "").replace("Dr", "").strip()
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(HCP).where(HCP.name.ilike(f"%{cleaned}%")).limit(5)
        )
        matches = result.scalars().all()
        return [
            {
                "id": hcp.id,
                "name": hcp.name,
                "specialty": hcp.specialty,
                "hospital_affiliation": hcp.hospital_affiliation,
            }
            for hcp in matches
        ]