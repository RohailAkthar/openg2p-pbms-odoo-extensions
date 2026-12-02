"""Readable dropdowns for the eligibility/entitlement domain editor (household registry).

The NSR registry stores the same answer in different spellings: older records use labels such as
"Palm leaves_Raffia_Thatch", records from the current intake form (nsr_household_intake.xlsx) use codes such as
"THATCH". Each dropdown option below is one plain-English answer that stands for ALL its stored spellings;
rule_sql.domain_to_sql expands the option into those values when it builds the SQL
(=/in -> IN (...), !=/not in -> NOT IN (...)).

Built from the values actually stored in the registry (distribution query on the ACTIVE households, 3 Dec 2026)
and the form's choice lists. Bare numeric codes found in some records are not offered (meaning unknown).
Add a stored spelling to the right option when new values appear in the registry.
"""

from odoo import fields, models

# field -> [(option key, label, [stored values])]
HOUSEHOLD_CHOICES = {
    "roof_dwelling": [
        ("corrugated_iron", "Corrugated iron sheets", ["Corrugated iron sheets", "CORRUGATED_IRON"]),
        ("thatch", "Thatch, palm leaves or raffia", ["Palm leaves_Raffia_Thatch", "THATCH"]),
        ("mud", "Mud", ["Mud"]),
        ("bamboo", "Bamboo", ["Bamboo"]),
        ("plastic_sheet", "Plastic sheet", ["PLASTIC_SHEET"]),
        ("wood", "Wood", ["Wood"]),
        ("tiles", "Roofing tiles", ["Roofing tiles", "TILE"]),
        ("concrete", "Cement or concrete", ["Cement_Concrete", "CONCRETE"]),
        ("other", "Other", ["OTHER"]),
    ],
    "floor_dwelling": [
        ("earth", "Earth or mud", ["Earth_Mud", "EARTH"]),
        ("straw", "Straw", ["Straw"]),
        ("plank", "Plank", ["Plank"]),
        ("wood_tile", "Wood or tile", ["Wood_Tile", "WOOD", "TILE"]),
        ("concrete", "Concrete or cement", ["Concrete", "CEMENT"]),
        ("other", "Other", ["OTHER"]),
    ],
    "drink_dwelling": [
        ("unprotected_well", "Unprotected dug well", ["Unprotected Dug Well", "UNPROTECTED_WELL"]),
        ("unprotected_spring", "Unprotected spring", ["Unprotected Spring"]),
        ("river", "River, stream or pond", ["River_Stream_Pond", "RIVER"]),
        ("surface_water", "Surface water", ["Surface Water"]),
        ("cart_drum", "Small cart or drum", ["With Small Cart_Drum"]),
        ("rainwater", "Rainwater", ["Rain Water", "RAINWATER"]),
        ("spring", "Spring (not stated if protected)", ["SPRING"]),
        ("protected_spring", "Protected spring", ["Protected Spring"]),
        ("protected_well", "Protected dug well", ["Protected Dug Well", "PROTECTED_WELL"]),
        ("borehole", "Tube well or borehole", ["Tube Well_Borehole", "BOREHOLE"]),
        ("public_tap", "Public tap", ["Public tap"]),
        ("piped_dwelling", "Piped into dwelling", ["Piped into Dwelling"]),
        ("piped_yard", "Piped into yard", ["Piped into yard"]),
        ("piped", "Piped water (not stated where)", ["PIPED"]),
        ("tanker", "Tanker truck", ["Tanker-truck", "TANKER_TRUCK"]),
        ("sachet", "Sachet water", ["Sachet Water"]),
        ("bottled", "Bottled water", ["Bottled Water"]),
        ("other", "Other", ["OTHER"]),
    ],
    "toilet_dwelling": [
        ("no_facility", "No facility (bush or field)", ["No Facilities_Bush_Field", "OPEN_DEFECATION"]),
        ("hanging", "Hanging or floating toilet", ["Hanging_Floating Toilet_Latrine"]),
        ("bucket", "Bucket", ["Bucket"]),
        ("pit_no_slab", "Pit latrine without slab", ["Pit Latrine without Slab"]),
        ("pit_slab", "Pit latrine with slab", ["Pit Latrine with Slab"]),
        ("pit", "Pit latrine (slab not stated)", ["PIT_LATRINE"]),
        ("vip", "Ventilated improved pit (VIP) latrine", ["VIP Latrine", "VENTILATED_IMPROVED_PIT"]),
        ("composting", "Composting toilet", ["Composting Toilet", "COMPOSTING_TOILET"]),
        ("flush_septic", "Flush to septic tank", ["Flush to Septic Tank"]),
        ("flush_pit", "Flush to pit latrine", ["Flush to Pit Latrine"]),
        ("flush_sewer", "Flush to piped sewer", ["Flush to Piped Sewer System"]),
        ("flush_elsewhere", "Flush to somewhere else", ["Flush to Somewhere else"]),
        ("flush_unknown", "Flush to unknown place", ["Flush to Unknown Place"]),
        ("flush", "Flush toilet (destination not stated)", ["FLUSH_TOILET"]),
        ("other", "Other", ["OTHER"]),
    ],
    "light_dwelling": [
        ("none", "No lighting", ["NONE"]),
        ("candle", "Candle", ["Candle"]),
        ("firewood", "Firewood", ["Firewood"]),
        ("kerosene", "Kerosene", ["Kerosene", "KEROSENE"]),
        ("battery", "Battery", ["Battery"]),
        ("gas", "Gas", ["Gas"]),
        ("generator", "Generator", ["Generator"]),
        ("solar", "Solar", ["Solar Panel", "SOLAR"]),
        ("electricity", "Electricity (grid)", ["Electricity", "GRID"]),
    ],
    "cook_dwelling": [
        ("firewood", "Firewood", ["Firewood", "FIREWOOD"]),
        ("animal_waste", "Animal waste or dung", ["Animal Waste", "DUNG"]),
        ("crop_residue", "Crop residue or sawdust", ["Crop Residue_Saw dust"]),
        ("charcoal", "Charcoal", ["Charcoal", "CHARCOAL"]),
        ("kerosene", "Kerosene or oil", ["Kerosene_Oil", "KEROSENE"]),
        ("gas", "Gas (LPG)", ["Gas", "LPG"]),
        ("biogas", "Biogas", ["BIOGAS"]),
        ("electricity", "Electricity", ["Electricity", "ELECTRICITY"]),
        ("other", "Other", ["OTHER"]),
    ],
    "livelihoods": [
        ("rain_fed_farming", "Rain-fed crop farming", ["Rain-fed crop farming", "RAIN_FED_CROP_FARMING"]),
        ("irrigated_farming", "Irrigated farming", ["Irrigated farming", "IRRIGATED_FARMING"]),
        ("livestock", "Livestock", ["Livestock", "LIVESTOCK"]),
        ("fishing", "Fishing", ["Fishing", "FISHING"]),
        ("informal_trade", "Informal trade or services", ["Informal trade/services", "INFORMAL_TRADE_SERVICES"]),
        ("salaried", "Salaried job (public or private)",
         ["Salaried (public or private)", "SALARIED_PUBLIC_OR_PRIVATE"]),
        ("remittances", "Remittances or pensions", ["Remittances/pensions", "REMITTANCES_PENSIONS"]),
        ("other", "Other", ["Other (specify)", "OTHER_SPECIFY"]),
    ],
}

# field -> {option key: [stored values]} (used by rule_sql when building SQL)
STORED_VALUES = {f: {key: values for key, _label, values in opts} for f, opts in HOUSEHOLD_CHOICES.items()}


def _selection(field):
    return [(key, label) for key, label, _values in HOUSEHOLD_CHOICES[field]]


class G2PHouseholdRegistryChoices(models.Model):
    _inherit = "g2p.household.registry"

    roof_dwelling = fields.Selection(_selection("roof_dwelling"), string="Roof material")
    floor_dwelling = fields.Selection(_selection("floor_dwelling"), string="Floor material")
    drink_dwelling = fields.Selection(_selection("drink_dwelling"), string="Drinking water source")
    toilet_dwelling = fields.Selection(_selection("toilet_dwelling"), string="Toilet facility")
    light_dwelling = fields.Selection(_selection("light_dwelling"), string="Lighting source")
    cook_dwelling = fields.Selection(_selection("cook_dwelling"), string="Cooking fuel")
    livelihoods = fields.Selection(_selection("livelihoods"), string="Main income source")
