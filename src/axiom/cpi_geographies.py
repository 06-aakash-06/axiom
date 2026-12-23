"""Versioned state/union-territory classification for the 2026 CPI capture.

Government source: https://www.india.gov.in/calendar?date=2026-06-28
The native CPI labels for Delhi and Dadra and Nagar Haveli and Daman and Diu
are mapped to the corresponding labels in that source. Refuse a changed native
universe rather than guessing its classification.
"""

STATES_2026 = frozenset({
    'Andhra Pradesh','Arunachal Pradesh','Assam','Bihar','Chhattisgarh','Goa','Gujarat',
    'Haryana','Himachal Pradesh','Jharkhand','Karnataka','Kerala','Madhya Pradesh','Maharashtra',
    'Manipur','Meghalaya','Mizoram','Nagaland','Odisha','Punjab','Rajasthan','Sikkim',
    'Tamil Nadu','Telangana','Tripura','Uttar Pradesh','Uttarakhand','West Bengal',
})
UNION_TERRITORIES_2026 = frozenset({
    'Andaman And Nicobar Islands','Chandigarh','Jammu And Kashmir','Ladakh','Lakshadweep',
    'NCT of Delhi','Puducherry','The Dadra And Nagar Haveli And Daman And Diu',
})
SOURCE_URI = 'https://www.india.gov.in/calendar?date=2026-06-28'


def states_in_capture(geographies):
    """Return native states only for the exact classified 2026 universe."""
    available = tuple(geographies)
    if (len(available) != len(set(available)) or
            set(available) != STATES_2026 | UNION_TERRITORIES_2026 | {'All India'}):
        return None
    return tuple(name for name in available if name in STATES_2026)
