"""Smart-city arrival planning for farmers coming to Mbare Musika.

There is no public congestion data for Mbare. Everything here is a transparent MODELLED proxy
(``congestion_profile.json``), and every slot is labelled ``basis = "modelled"``. Never present it
as measured traffic.
"""

from .arrival import CongestionProfile, Slot, default_profile, load_profile, recommend_arrival

__all__ = ["CongestionProfile", "Slot", "default_profile", "load_profile", "recommend_arrival"]
