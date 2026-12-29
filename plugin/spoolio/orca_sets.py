# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.
"""OrcaSlicer's filament settings as Edit Spool lists them, by its own tabs and groups."""

ENUMS = {
    "overhang_fan_threshold": ("0%", "10%", "25%", "50%", "75%", "95%"),
    "filament_z_hop_types": ("Auto Lift", "Normal Lift", "Slope Lift", "Spiral Lift"),
    "filament_retract_lift_enforce": ("All Surfaces", "Top Only", "Bottom Only", "Top and Bottom"),
}

# key|name|type|unit
TABLE = """
# Filament
## Basic Information
filament_soluble|Soluble Material|bool
filament_is_support|Support Material|bool
filament_change_length|Filament Ramming Length|num|mm
required_nozzle_HRC|Required Nozzle HRC|int
filament_adhesiveness_category|Adhesiveness Category|int
filament_shrink|Shrinkage (XY)|pct|%
filament_shrinkage_compensation_z|Shrinkage (Z)|pct|%
temperature_vitrification|Softening Temperature|int|°C
idle_temperature|Idle Temperature|int|°C
nozzle_temperature_range_low|Recommended Nozzle Temperature (Min)|int|°C
nozzle_temperature_range_high|Recommended Nozzle Temperature (Max)|int|°C
## Flow Ratio and Pressure Advance
pellet_flow_coefficient|Pellet Flow Coefficient|num
adaptive_pressure_advance|Adaptive Pressure Advance|bool
adaptive_pressure_advance_overhangs|Adaptive Pressure Advance Within Features|bool
adaptive_pressure_advance_bridges|Pressure Advance for Bridges|num
adaptive_pressure_advance_model|Adaptive Pressure Advance Measurements|text
## Chamber Temperature
activate_chamber_temp_control|Activate Chamber Temperature Control|bool
chamber_temperature|Chamber Temperature|int|°C
chamber_minimal_temperature|Minimum Chamber Temperature|int|°C
## Nozzle Temperature
nozzle_temperature_initial_layer|First Layer Nozzle Temperature|int|°C
nozzle_temperature|Nozzle Temperature|int|°C
## Bed Temperature
supertack_plate_temp_initial_layer|First Layer Bed Temperature (Cool Plate SuperTack)|int|°C
supertack_plate_temp|Bed Temperature (Cool Plate SuperTack)|int|°C
cool_plate_temp_initial_layer|First Layer Bed Temperature (Cool Plate)|int|°C
cool_plate_temp|Bed Temperature (Cool Plate)|int|°C
textured_cool_plate_temp_initial_layer|First Layer Bed Temperature (Textured Cool Plate)|int|°C
textured_cool_plate_temp|Bed Temperature (Textured Cool Plate)|int|°C
eng_plate_temp_initial_layer|First Layer Bed Temperature (Engineering Plate)|int|°C
eng_plate_temp|Bed Temperature (Engineering Plate)|int|°C
hot_plate_temp_initial_layer|First Layer Bed Temperature (Smooth PEI)|int|°C
hot_plate_temp|Bed Temperature (Smooth PEI)|int|°C
textured_plate_temp_initial_layer|First Layer Bed Temperature (Textured PEI)|int|°C
textured_plate_temp|Bed Temperature (Textured PEI)|int|°C
## Volumetric Speed
filament_adaptive_volumetric_speed|Adaptive Volumetric Speed|bool
filament_max_external_volumetric_speed|Max External Volumetric Speed|num|mm³/s
# Cooling
## Cooling for Specific Layer
close_fan_the_first_x_layers|No Fan for the First Layers|int|layers
initial_layer_fan_speed|First Layer Fan Speed|int|%
full_fan_speed_layer|Full Fan Speed at Layer|int
## Part Cooling Fan
fan_min_speed|Min Fan Speed|num|%
fan_cooling_layer_time|Min Fan Speed Layer Time|num|s
fan_max_speed|Max Fan Speed|num|%
slow_down_layer_time|Slow Down Layer Time|num|s
reduce_fan_stop_start_freq|Keep Fan Always On|bool
slow_down_for_layer_cooling|Slow Printing Down for Better Layer Cooling|bool
dont_slow_down_outer_wall|Don't Slow Down Outer Walls|bool
slow_down_min_speed|Min Print Speed|num|mm/s
enable_overhang_bridge_fan|Force Cooling for Overhangs and Bridges|bool
overhang_fan_threshold|Overhang Cooling Activation Threshold|enum
overhang_fan_speed|Overhang Fan Speed|int|%
internal_bridge_fan_speed|Internal Bridges Fan Speed|int|%
support_material_interface_fan_speed|Support Interface Fan Speed|int|%
ironing_fan_speed|Ironing Fan Speed|int|%
## Auxiliary Part Cooling Fan
additional_cooling_fan_speed|Auxiliary Fan Speed|int|%
## Exhaust Fan
activate_air_filtration|Activate Air Filtration|bool
activate_air_filtration_during_print|Exhaust Fan During Print|bool
during_print_exhaust_fan_speed|Exhaust Fan Speed During Print|int|%
activate_air_filtration_on_completion|Exhaust Fan After Print|bool
complete_print_exhaust_fan_speed|Exhaust Fan Speed After Print|int|%
# Setting Overrides
## Retraction
filament_retraction_length|Retraction Length|num|mm
filament_z_hop|Z-hop Height|num|mm
filament_z_hop_types|Z-hop Type|enum
filament_retract_lift_above|Z-hop Lower Boundary|num|mm
filament_retract_lift_below|Z-hop Upper Boundary|num|mm
filament_retract_lift_enforce|Z-hop on Surfaces|enum
filament_retraction_speed|Retraction Speed|num|mm/s
filament_deretraction_speed|Deretraction Speed|num|mm/s
filament_retract_restart_extra|Extra Length on Restart|num|mm
filament_retraction_minimum_travel|Travel Distance Threshold|num|mm
filament_retract_when_changing_layer|Retract on Layer Change|bool
filament_wipe|Wipe While Retracting|bool
filament_wipe_distance|Wipe Distance|num|mm
filament_retract_before_wipe|Retract Amount Before Wipe|pct|%
filament_retract_after_wipe|Retract Amount After Wipe|pct|%
filament_long_retractions_when_cut|Long Retraction When Cut|bool
filament_retraction_distances_when_cut|Retraction Distance When Cut|num|mm
filament_seam_gap|Seam Gap|mix|mm or %
## Retraction When Switching Material
filament_retract_length_toolchange|Retraction Length (Toolchange)|num|mm
filament_retract_restart_extra_toolchange|Extra Length on Restart (Toolchange)|num|mm
## Ironing
filament_ironing_flow|Ironing Flow|pct|%
filament_ironing_spacing|Ironing Line Spacing|num|mm
filament_ironing_inset|Ironing Inset|num|mm
filament_ironing_speed|Ironing Speed|num|mm/s
# Advanced
## G-code
filament_start_gcode|Filament Start G-code|text
filament_change_extrusion_role_gcode|Change Extrusion Role G-code|text
filament_end_gcode|Filament End G-code|text
# Multimaterial
## Wipe Tower
filament_minimal_purge_on_wipe_tower|Minimal Purge on Wipe Tower|num|mm³
filament_tower_interface_pre_extrusion_dist|Interface Layer Pre-Extrusion Distance|num|mm
filament_tower_interface_pre_extrusion_length|Interface Layer Pre-Extrusion Length|num|mm
filament_tower_ironing_area|Tower Ironing Area|num|mm²
filament_tower_interface_purge_volume|Interface Layer Purge Length|num|mm
filament_tower_interface_print_temp|Interface Layer Print Temperature|int|°C
## Prime Volume
filament_prime_volume|Prime Volume (Filament Change)|num|mm³
filament_prime_volume_nc|Prime Volume (Hotend Change)|num|mm³
## Multi Filament
long_retractions_when_ec|Long Retraction on Extruder Change|bool
retraction_distances_when_ec|Retraction Distance on Extruder Change|num|mm
## Tool Change with One Extruder
filament_loading_speed_start|Loading Speed at the Start|num|mm/s
filament_loading_speed|Loading Speed|num|mm/s
filament_unloading_speed_start|Unloading Speed at the Start|num|mm/s
filament_unloading_speed|Unloading Speed|num|mm/s
filament_toolchange_delay|Delay After Unloading|num|s
filament_cooling_moves|Number of Cooling Moves|int
filament_cooling_initial_speed|Speed of the First Cooling Move|num|mm/s
filament_cooling_final_speed|Speed of the Last Cooling Move|num|mm/s
filament_stamping_loading_speed|Stamping Loading Speed|num|mm/s
filament_stamping_distance|Stamping Distance|num|mm
## Tool Change with Several Extruders
filament_multitool_ramming|Multi-Tool Ramming|bool
filament_multitool_ramming_volume|Multi-Tool Ramming Volume|num|mm³
filament_multitool_ramming_flow|Multi-Tool Ramming Flow|num|mm³/s
"""


def _parse() -> list[dict]:
    out, tab, grp = [], "", ""
    for ln in TABLE.strip().splitlines():
        if ln.startswith("## "):
            grp = ln[3:]
        elif ln.startswith("# "):
            tab = ln[2:]
        else:
            k, name, t, u = (ln.split("|") + [""])[:4]
            out.append({"k": k, "l": name, "p": tab, "g": grp, "t": t, "u": u, "e": list(ENUMS.get(k, ()))})
    return out


SETS = _parse()
SET_NAMES = {s["k"]: s["l"] for s in SETS}
