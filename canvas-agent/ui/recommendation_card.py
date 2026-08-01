"""Displays the single recommended task from core.recommendation.recommend,
shown in the main window's Recommend tab."""

import webbrowser

import customtkinter as ctk

from core import dates

_NEXT_STEP_COLOR = "#f5a623"


class RecommendationCard(ctk.CTkFrame):
    def __init__(self, master, recommendation: dict, **kwargs):
        super().__init__(master, corner_radius=8, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        assignment = recommendation["assignment"]
        row = 0

        ctk.CTkLabel(
            self,
            text=f'Work on: {assignment["name"]}',
            font=ctk.CTkFont(size=15, weight="bold"),
            anchor="w",
            wraplength=300,
            justify="left",
        ).grid(row=row, column=0, sticky="w", padx=14, pady=(12, 2))
        row += 1

        ctk.CTkLabel(
            self,
            text=f'Due: {dates.format_due_label(assignment["due_at"])}',
            font=ctk.CTkFont(size=12),
            text_color="gray",
            anchor="w",
        ).grid(row=row, column=0, sticky="w", padx=14)
        row += 1

        ctk.CTkLabel(
            self,
            text=f'Estimated time: {recommendation["estimate_low"]}-{recommendation["estimate_high"]} min',
            font=ctk.CTkFont(size=12),
            text_color="gray",
            anchor="w",
        ).grid(row=row, column=0, sticky="w", padx=14, pady=(0, 8))
        row += 1

        ctk.CTkLabel(
            self,
            text=f'Why: {recommendation["why"]}',
            font=ctk.CTkFont(size=12),
            anchor="w",
            wraplength=300,
            justify="left",
        ).grid(row=row, column=0, sticky="w", padx=14, pady=(0, 8))
        row += 1

        if recommendation["next_step"]:
            ctk.CTkLabel(
                self,
                text=f'Next step: {recommendation["next_step"]}',
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=_NEXT_STEP_COLOR,
                anchor="w",
                wraplength=300,
                justify="left",
            ).grid(row=row, column=0, sticky="w", padx=14, pady=(0, 8))
            row += 1

        url = assignment.get("html_url")
        if url:
            ctk.CTkButton(
                self, text="View Assignment", command=lambda: webbrowser.open(url)
            ).grid(row=row, column=0, padx=14, pady=(0, 12))
