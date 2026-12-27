# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.


TUNE = (("flow", "filament_flow_ratio", "Flow Ratio", "filament_flow_ratio", ""),
        ("pa", "pressure_advance", "Pressure Advance", "pressure_advance", ""),
        ("mvs", "filament_max_volumetric_speed", "Max Volumetric Speed", "filament_max_volumetric_speed", "mm³/s"),
        ("rlen", "filament_retraction_length", "Retraction Length", "filament_retraction_length", "mm"),
        ("rspd", "filament_retraction_speed", "Retraction Speed", "filament_retraction_speed", "mm/s"))
TUNE_KEYS = {t[1] for t in TUNE}
TUNE_OLD = {"flow": "flow_ratio", "mvs": "max_volumetric_speed", "rlen": "retraction_length", "rspd": "retraction_speed"}
PA_BY = "pressure_advance_printers"
NZ = "_nozzles"
NZ_KEYS = {t[1] + NZ for t in TUNE}
PA_BYN = PA_BY + NZ
SZ = "_sizes"
SZ_KEYS = {t[1] + SZ for t in TUNE}
EXTS = ("Direct Drive", "Bowden")
NZ_ORDER = ("Standard", "High Flow", "TPU High Flow", "E3D High Flow", "Extra High Flow")
TAKE = ("colour", "temps", "dens", "cost")
PRESET_RESERVED_KEYS = (
    {"type", "name", "from", "version", "instantiation", "inherits",
     "filament_settings_id", "compatible_printers", "compatible_printers_condition", "tag"}
    | set(TUNE_OLD.values()) | {PA_BY, PA_BYN, "orca_settings"} | NZ_KEYS | SZ_KEYS
)
BED_KEYS = tuple(f"{x}_plate_temp{y}" for x in ("supertack", "cool", "textured_cool", "eng", "hot", "textured")
                 for y in ("", "_initial_layer"))
TEMP_PREVIEW_KEYS = {"nozzle_temperature", "nozzle_temperature_initial_layer", *BED_KEYS}


ORCA_INT = {
    "filament_printable", "filament_extruder_compatibility", "filament_adhesiveness_category",
    "filament_tower_interface_print_temp", "nozzle_temperature", "nozzle_temperature_initial_layer",
    "cool_plate_temp", "textured_cool_plate_temp", "eng_plate_temp", "hot_plate_temp", "textured_plate_temp",
    "cool_plate_temp_initial_layer", "textured_cool_plate_temp_initial_layer", "eng_plate_temp_initial_layer",
    "hot_plate_temp_initial_layer", "textured_plate_temp_initial_layer", "supertack_plate_temp_initial_layer",
    "supertack_plate_temp", "temperature_vitrification", "overhang_fan_speed", "close_fan_the_first_x_layers",
    "close_additional_fan_first_x_layers", "full_fan_speed_layer", "initial_layer_fan_speed",
    "additional_fan_full_speed_layer", "during_print_exhaust_fan_speed", "complete_print_exhaust_fan_speed",
    "additional_cooling_fan_speed", "nozzle_temperature_range_low", "nozzle_temperature_range_high",
    "chamber_temperature", "chamber_temperatures", "support_material_interface_fan_speed", "internal_bridge_fan_speed",
    "ironing_fan_speed", "filament_cooling_moves", "chamber_minimal_temperature", "idle_temperature",
    "filament_flush_temp", "filament_flush_temp_fast", "filament_pre_cooling_temperature",
    "filament_pre_cooling_temperature_nc", "required_nozzle_HRC"}
ORCA_BOOL = {
    "filament_soluble", "filament_is_support", "filament_adaptive_volumetric_speed", "reduce_fan_stop_start_freq",
    "dont_slow_down_outer_wall", "slow_down_for_layer_cooling", "enable_overhang_bridge_fan", "activate_air_filtration",
    "activate_air_filtration_during_print", "activate_air_filtration_on_completion", "enable_pressure_advance",
    "adaptive_pressure_advance", "adaptive_pressure_advance_overhangs", "filament_multitool_ramming",
    "activate_chamber_temp_control", "long_retractions_when_ec", "filament_wipe", "filament_retract_when_changing_layer",
    "filament_long_retractions_when_cut"}
ORCA_PCT = {"filament_shrink", "filament_shrinkage_compensation_z", "filament_ironing_flow", "filament_retract_before_wipe",
            "filament_retract_after_wipe", "filament_seam_gap"}
DEC_RX = r"-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?"
