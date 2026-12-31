import customtkinter as ctk

# Palette
BG           = "#0B0D12"   # deep charcoal
SURFACE      = "#0B0B0F"   # card base
SURFACE_2    = "#15151D"   # elevated
SURFACE_3    = "#1E1E29"   # hover / input
BORDER       = "#2A2A38"
BORDER_SOFT  = "#1B2029"
TEXT         = "#FFFFFF"
TEXT_DIM     = "#B8B8C7"
TEXT_MUTED   = "#5C6473"
ACCENT       = "#8B5CF6"   # electric violet
ACCENT_HOV   = "#7C3AED"
ACCENT_GLOW  = "#60A5FA"
SUCCESS      = "#10B981"
SUCCESS_HOV  = "#059669"
SUCCESS_BG   = "#0E2A22"
SUCCESS_BDR  = "#1F5A45"
ERROR        = "#F87171"
ERROR_BG     = "#2A1215"
ERROR_BDR    = "#6B242B"
WARNING      = "#FBBF24"
FONT_FAMILY  = "Segoe UI Variable"


def make_font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)
