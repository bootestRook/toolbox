"""Set shared defaults for Tk controls whose page does not specify an appearance."""
def apply(ctk):
    ctk.set_appearance_mode("light")
    theme = ctk.ThemeManager.theme
    ink, muted, line = "#191A23", "#595C70", "#DFE0E9"
    accent, action, hover = "#5142AD", "#5948B7", "#49399F"
    fill, selected, field = "#EDEEF8", "#EFEDFD", "#F6F6FA"
    theme["CTk"].update(fg_color="#F3F3F8")
    theme["CTkFrame"].update(fg_color="#FFFFFF",top_fg_color=field,border_color=line,corner_radius=16)
    theme["CTkFont"].update(family="Microsoft YaHei UI")
    theme["CTkButton"].update(fg_color=action,hover_color=hover,text_color="white",
                              text_color_disabled="#DCD9EA",corner_radius=17)
    theme["CTkEntry"].update(fg_color=field,text_color=ink,placeholder_text_color=muted,
                             border_color=line,border_width=1,corner_radius=11)
    theme["CTkCheckBox"].update(fg_color=action,hover_color=hover,border_color="#888599",text_color=ink)
    theme["CTkSwitch"].update(fg_color="#B6B4C1",progress_color=action,button_color="white",button_hover_color=fill)
    theme["CTkRadioButton"].update(fg_color=action,hover_color=hover,border_color="#888599",text_color=ink)
    theme["CTkOptionMenu"].update(fg_color=fill,button_color=fill,button_hover_color="#DFD9F5",text_color=accent,corner_radius=11)
    theme["CTkComboBox"].update(fg_color=field,button_color=fill,button_hover_color=selected,
                                border_color=line,text_color=ink,border_width=1,corner_radius=11)
    theme["CTkSegmentedButton"].update(fg_color=fill,selected_color="#DDD8F5",selected_hover_color="#D3CBF1",
                                       unselected_color=fill,unselected_hover_color=selected,text_color=ink,corner_radius=14)
    theme["CTkProgressBar"].update(fg_color=fill,progress_color=action)
    theme["CTkSlider"].update(progress_color=accent,button_color=action,button_hover_color=hover)
    theme["DropdownMenu"].update(fg_color="white",hover_color=selected,text_color=ink)

