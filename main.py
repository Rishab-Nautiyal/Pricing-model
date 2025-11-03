#!/usr/bin/env python3
"""
Professional ITAD Laptop Buyback Calculator
Using your exact pricing logic with enhanced GUI design
Built with PyQt5 for modern, business-ready interface
Updated with PyInstaller-compatible file handling
"""

import sys
import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Tuple, List, Optional

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFormLayout, QLabel, QLineEdit, QComboBox, QPushButton,
    QTextEdit, QTableWidget, QTableWidgetItem, QGroupBox, QScrollArea,
    QMessageBox, QFileDialog, QSplitter, QFrame, QHeaderView, QSpacerItem,
    QSizePolicy, QTabWidget, QSpinBox, QListWidget, QStackedWidget, QSlider
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread, pyqtSlot
from PyQt5.QtGui import QFont, QIcon, QPalette, QColor, QPixmap

# ===============================================================================
# FILE PATH UTILITIES FOR PYINSTALLER COMPATIBILITY
# ===============================================================================

def get_data_directory():
    """Get directory for storing user data files (history, exports)"""
    if hasattr(sys, 'frozen'):
        # Running as compiled executable - use executable directory
        return os.path.dirname(sys.executable)
    else:
        # Running as Python script - use script directory
        return os.path.dirname(os.path.abspath(__file__))

def find_csv_file(filename):
    """
    Try multiple locations to find the CSV file.
    Returns the full path if found, otherwise returns None.
    """
    search_paths = []

    # Add PyInstaller temp path if running as an executable
    if hasattr(sys, '_MEIPASS'):
        search_paths.append(sys._MEIPASS)

    # Add executable/script directory
    base_path = os.path.dirname(sys.executable if hasattr(sys, 'frozen') else os.path.abspath(__file__))
    search_paths.append(base_path)

    # Add current working directory as a fallback
    search_paths.append(os.getcwd())

    for path in search_paths:
        full_path = os.path.join(path, filename)
        if os.path.exists(full_path):
            return full_path

    return None

# ===============================================================================
# YOUR EXACT PRICING LOGIC (Enhanced with file path fixes)
# ===============================================================================

def parse_storage(value: str) -> int:
    """
    Convert storage string like '256 GB', '1 TB', or '512GB' into integer GB.
    TB is converted to 1000 GB (change to 1024 if you prefer binary conversion).
    """
    if not value:
        return 0

    value = str(value).strip().upper()

    # Handle empty or invalid values
    if not value:
        return 0

    try:
        if "TB" in value:
            # Extract numeric part and convert to GB
            numeric_part = ''.join(c for c in value if c.isdigit() or c == '.')
            if numeric_part:
                return int(float(numeric_part) * 1000)
            else:
                return 0
        elif "GB" in value:
            # Extract numeric part
            numeric_part = ''.join(c for c in value if c.isdigit() or c == '.')
            if numeric_part:
                return int(float(numeric_part))
            else:
                return 0
        else:
            # Assume it's already numeric
            return int(float(value))
    except (ValueError, TypeError):
        print(f"[WARNING] Could not parse storage value: {value}")
        return 0

class LaptopBuybackCalculator:
    """
    Integrated ITAD buy-back calculator.
    Base configuration prices are read once from laptop_base_prices.csv at initialization.
    Enhanced with PyInstaller-compatible file handling.
    """
    def __init__(self, price_file: str = 'laptop_base_prices.csv'):
        self.base_pricing: dict = {}

        # Load base prices with enhanced file finding
        csv_path = find_csv_file(price_file)

        if not csv_path:
            raise FileNotFoundError(f"Pricing file '{price_file}' not found.")

        try:
            with open(csv_path, 'r', newline='', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames:
                    raise ValueError("CSV file is empty or has no headers.")

                reader.fieldnames = [name.strip() for name in reader.fieldnames]

                # Dynamically find column names
                processor_key = next((key for key in reader.fieldnames if 'processor' in key.lower()), None)
                generation_key = next((key for key in reader.fieldnames if 'generation' in key.lower()), None)
                ram_key = next((key for key in reader.fieldnames if 'ram' in key.lower()), None)
                ssd_key = next((key for key in reader.fieldnames if 'ssd' in key.lower()), None)
                price_key = next((key for key in reader.fieldnames if 'price' in key.lower()), None)

                if not all([processor_key, generation_key, ram_key, ssd_key, price_key]):
                    raise ValueError("CSV file is missing required columns (Processor, Generation, RAM, SSD, Price).")

                for row in reader:
                    try:
                        fam = row[processor_key].strip()
                        gen = row[generation_key].strip()
                        ram = parse_storage(row[ram_key])
                        ssd = parse_storage(row[ssd_key])
                        price = int(float(row[price_key]))

                        self.base_pricing[(fam, gen, ram, ssd)] = price
                    except (KeyError, ValueError) as e:
                        # Log and skip invalid rows
                        continue

        except Exception as e:
            raise IOError(f"Error loading pricing data: {e}")

        if not self.base_pricing:
            self._create_default_pricing()

        # 2) BRAND / AGE / CONDITION FACTORS
        self.brand_multipliers = {
            'Dell': 1.00, 'HP': 0.98, 'Lenovo': 0.95,
            'Apple': 1.50, 'Acer': 0.92, 'Asus': 0.94
        }
        self.age_multipliers = {0: 1.0, 1: 0.98, 2: 0.95, 3: 0.90,
                                4: 0.70, 5: 0.60, 6: 0.50}
        self.condition_multipliers = {
            'Excellent': 1.0, 'Very Good': 0.98, 'Good': 0.95,
            'Fair': 0.70, 'Poor': 0.60
        }

        # 3) DAMAGE / AVAILABILITY DEDUCTIONS
        self.damage_deductions = {
            'dents': {'None': 0, 'Minor': -0.02,
                        'Moderate': -0.05, 'Major': -0.10},
            'hinge_damage': {'Perfect': 0, 'Slightly Loose': -0.03,
                                'Loose/Wobbly': -0.07, 'Cracked': -0.10,
                                'Broken': -0.15},
            'display_damage': {'Perfect': 0, 'Minor Scratches': -0.03,
                                'Dead Pixels (1-5)': -0.05,
                                'Dead Pixels (6+)': -0.10,
                                'Lines/Distortion': -0.15,
                                'Cracked Screen': -0.40,
                                'Not Working': -0.60},
            'battery_condition': {'Excellent (80-100%)': 0,
                                    'Good (60-79%)': -0.02,
                                    'Fair (40-59%)': -0.05,
                                    'Poor (20-39%)': -0.10,
                                    'Very Poor (0-19%)': -0.15,
                                    'Not Working': -0.20},
            # NEW CONDITIONS
            'body_panel': {
                'Not Damaged': 0.0,
                'Damaged': -0.05,
                'Painted': -0.03,
                'Repaired': -0.04,
                'Non-repaired': -0.06
            },
            'trackpad': {
                'Working': 0.0,
                'Not Working': -0.10
            },
            'keyboard': {
                'Working': 0.0,
                'Keys Missing': -0.05,
                'Not Working': -0.10
            }
            # REMOVED: hdd_ssd_availability and ram_availability
        }

    def _create_default_pricing(self):
        """Create default pricing data as fallback"""
        print("[INFO] Creating default pricing configuration")
        default_configs = [
            ('i5', '8th', 8, 256, 25000),
            ('i5', '10th', 8, 256, 30000),
            ('i7', '8th', 16, 512, 35000),
            ('i7', '10th', 16, 512, 40000),
        ]

        for fam, gen, ram, ssd, price in default_configs:
            self.base_pricing[(fam, gen, ram, ssd)] = price

    def get_available_options(self) -> dict:
        """Quick reference for UI / validation."""
        if not self.base_pricing:
            return {
                'processors': [],
                'generations': [],
                'ram_gb': [],
                'ssd_gb': [],
                'brands': list(self.brand_multipliers),
                'conditions': list(self.condition_multipliers),
                'body_panel': list(self.damage_deductions['body_panel'].keys()),
                'trackpad': list(self.damage_deductions['trackpad'].keys()),
                'keyboard': list(self.damage_deductions['keyboard'].keys())
                # REMOVED: hdd_ssd_availability and ram_availability
            }

        try:
            fams, gens, rams, ssds = zip(*self.base_pricing.keys())

            # Add "No RAM" and "No SSD/HDD" options
            ram_options = sorted(set(rams))
            ssd_options = sorted(set(ssds))

            # Add 0 for "No RAM" and "No SSD/HDD" if not already present
            if 0 not in ram_options:
                ram_options = [0] + ram_options
            if 0 not in ssd_options:
                ssd_options = [0] + ssd_options

            return {
                'processors': sorted(set(fams)),
                'generations': sorted(set(gens),
                                        key=lambda g: int(g.rstrip('stndrdth')) if g.rstrip('stndrdth').isdigit() else g),
                'ram_gb': ram_options,
                'ssd_gb': ssd_options,
                'brands': list(self.brand_multipliers),
                'conditions': list(self.condition_multipliers),
                'body_panel': list(self.damage_deductions['body_panel'].keys()),
                'trackpad': list(self.damage_deductions['trackpad'].keys()),
                'keyboard': list(self.damage_deductions['keyboard'].keys())
                # REMOVED: hdd_ssd_availability and ram_availability
            }
        except Exception as e:
            print(f"[ERROR] Error getting available options: {e}")
            return self._get_default_options()

    def _get_default_options(self):
        """Provide default options if pricing data is unavailable"""
        return {
            'processors': ['i5', 'i7'],
            'generations': ['8th', '10th'],
            'ram_gb': [0, 8, 16],  # Added 0 for "No RAM"
            'ssd_gb': [0, 256, 512],  # Added 0 for "No SSD/HDD"
            'brands': list(self.brand_multipliers.keys()),
            'conditions': list(self.condition_multipliers.keys()),
            'body_panel': list(self.damage_deductions['body_panel'].keys()),
            'trackpad': list(self.damage_deductions['trackpad'].keys()),
            'keyboard': list(self.damage_deductions['keyboard'].keys())
            # REMOVED: hdd_ssd_availability and ram_availability
        }

    def calculate_buyback_price(
        self, processor_family: str, generation: str,
        ram_gb: int, ssd_gb: int, brand: str,
        overall_condition: str, age_years: int,
        dents: str, hinge_damage: str,
        display_damage: str, battery_condition: str,
        body_panel: str, trackpad: str,
        keyboard: str
    ) -> dict:

        # Validate required parameters
        if not all([processor_family, generation, brand]):
            return {'error': 'Missing required parameters: Processor, Generation, and Brand.'}

        try:
            ram_gb = int(ram_gb)
            ssd_gb = int(ssd_gb)
            age_years = int(age_years)
        except (ValueError, TypeError):
            return {'error': 'Invalid numeric parameters for RAM, SSD, or Age.'}

        # Find base configuration
        key = (processor_family, generation, ram_gb, ssd_gb)

        if key not in self.base_pricing:
            matching_configs = [
                (ram, ssd, price) for (p, g, ram, ssd), price in self.base_pricing.items()
                if p == processor_family and g == generation
            ]

            if not matching_configs:
                return {'error': f'No pricing found for {processor_family} {generation}.'}

            # Find the closest configuration by RAM and SSD
            closest_config = min(matching_configs, key=lambda x: (abs(x[0] - ram_gb), abs(x[1] - ssd_gb)))
            price = closest_config[2]
        else:
            price = self.base_pricing[key]

        # Apply deductions for missing components
        if ram_gb == 0:
            price -= 1000
        if ssd_gb == 0:
            price -= 1000

        # Apply multipliers
        try:
            price *= self.brand_multipliers[brand]

            age_multiplier = self.age_multipliers.get(age_years, self.age_multipliers.get(max(self.age_multipliers.keys())))
            price *= age_multiplier

            price *= self.condition_multipliers[overall_condition]
        except KeyError as e:
            return {'error': f'Invalid selection: {e}'}

        # Apply damage deductions
        try:
            deductions = [
                ('dents', dents),
                ('hinge_damage', hinge_damage),
                ('display_damage', display_damage),
                ('battery_condition', battery_condition),
                ('body_panel', body_panel),
                ('trackpad', trackpad),
                ('keyboard', keyboard)
            ]

            for category, value in deductions:
                deduction = self.damage_deductions[category][value]
                price *= (1 + deduction)
        except KeyError as e:
            return {'error': f'Invalid damage selection: {e}'}

        score = self.calculate_condition_score(overall_condition, dents, hinge_damage, display_damage, battery_condition, body_panel, trackpad, keyboard)

        return {'final_buyback_price': round(max(price, 0)), 'score': score}

    def calculate_condition_score(self, *conditions):
        """Calculates a score out of 100 based on the selected conditions."""
        max_score = 100
        deduction = 0

        # Simple scoring: each non-perfect condition deducts points
        for condition in conditions:
            if condition not in ['Excellent', 'None', 'Perfect', 'Not Damaged', 'Working', 'Excellent (80-100%)']:
                deduction += 5 # Arbitrary deduction for each issue

        return max(0, max_score - deduction)

# ===============================================================================
# ENHANCED GUI APPLICATION CLASS (ORIGINAL UI WITH FIXED LOGIC)
# ===============================================================================

class ITADPricingApp(QMainWindow):
    """
    Professional ITAD Laptop Buyback Calculator GUI Application
    Using your exact pricing logic with enhanced professional design
    Enhanced with PyInstaller-compatible file handling
    """

    def __init__(self):
        super().__init__()

        # Initialize calculator with your exact logic
        try:
            self.calculator = LaptopBuybackCalculator()
        except Exception as e:
            QMessageBox.critical(None, "Initialization Error",
                                f"Failed to initialize calculator:\n{str(e)}\n\n"
                                f"Please ensure 'laptop_base_prices.csv' is available.")
            sys.exit(1)

        # Initialize history with proper file path
        self.history_file = os.path.join(get_data_directory(), 'pricing_history.json')
        self.history = self._load_history()
        self.current_result = None

        # Setup UI
        self._init_ui()
        self._apply_styles()
        self._connect_signals()
        self._populate_dropdowns()

    def _init_ui(self):
        """Initialize the user interface with the new design."""
        self.setWindowTitle("ITAD Pricing Calculator - Modern Edition")
        self.setGeometry(100, 100, 1200, 800)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setSpacing(0)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self._create_sidebar(main_layout)
        self._create_content_area(main_layout)

    def _create_sidebar(self, parent_layout):
        """Creates the left navigation sidebar."""
        sidebar_widget = QWidget()
        sidebar_widget.setObjectName("sidebar")
        sidebar_layout = QVBoxLayout(sidebar_widget)

        title_label = QLabel("ITAD Calculator")
        title_label.setObjectName("sidebarTitle")
        sidebar_layout.addWidget(title_label)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("navList")
        self.nav_list.addItems(["Laptop", "Desktop", "Monitor", "Settings"])
        sidebar_layout.addWidget(self.nav_list)

        parent_layout.addWidget(sidebar_widget)

    def _create_content_area(self, parent_layout):
        """Creates the main content area with a stacked layout."""
        self.content_stack = QStackedWidget()

        laptop_page = self._create_laptop_page()
        self.content_stack.addWidget(laptop_page)

        desktop_page = QLabel("Desktop Pricing Page (Placeholder)")
        desktop_page.setAlignment(Qt.AlignCenter)
        self.content_stack.addWidget(desktop_page)

        monitor_page = QLabel("Monitor Pricing Page (Placeholder)")
        monitor_page.setAlignment(Qt.AlignCenter)
        self.content_stack.addWidget(monitor_page)

        settings_page = QLabel("Settings Page (Placeholder)")
        settings_page.setAlignment(Qt.AlignCenter)
        self.content_stack.addWidget(settings_page)

        parent_layout.addWidget(self.content_stack, 1)

    def _create_laptop_page(self):
        """Creates the main widget for the laptop pricing calculator."""
        laptop_widget = QWidget()
        main_layout = QVBoxLayout(laptop_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        self._create_action_buttons(main_layout)

        content_splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(content_splitter, 1)

        self._create_input_form(content_splitter)
        self._create_results_panel(content_splitter)

        content_splitter.setSizes([720, 880])

        return laptop_widget

    def _create_action_buttons(self, parent_layout):
        """Create main action buttons with professional styling"""
        button_frame = QFrame()
        button_frame.setObjectName("buttonFrame")
        button_layout = QHBoxLayout(button_frame)
        button_layout.setSpacing(12)

        self.calc_button = QPushButton(" Calculate Price")
        self.calc_button.setObjectName("primaryButton")
        self.calc_button.setToolTip("Calculate the buyback price based on the selected options.")

        self.reset_button = QPushButton(" Reset")
        self.reset_button.setObjectName("secondaryButton")
        self.reset_button.setToolTip("Reset the form to default values.")

        self.save_button = QPushButton(" Save")
        self.save_button.setObjectName("secondaryButton")
        self.save_button.setToolTip("Save the current result to the history table.")

        self.export_button = QPushButton(" Export")
        self.export_button.setObjectName("accentButton")
        self.export_button.setToolTip("Export the pricing history to a CSV file.")

        for button in [self.calc_button, self.reset_button, self.save_button, self.export_button]:
            button.setMinimumHeight(45)
            button_layout.addWidget(button)

        button_layout.addStretch()
        parent_layout.addWidget(button_frame)

    def _create_input_form(self, parent_splitter):
        """Create the input form panel with professional layout"""
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)

        basic_group = self._create_basic_info_group()
        form_layout.addWidget(basic_group)

        hardware_group = self._create_hardware_group()
        form_layout.addWidget(hardware_group)

        condition_group = self._create_condition_group()
        form_layout.addWidget(condition_group)

        damage_group = self._create_damage_group()
        form_layout.addWidget(damage_group)

        form_layout.addStretch()

        scroll_area.setWidget(form_widget)
        parent_splitter.addWidget(scroll_area)

    def _create_basic_info_group(self):
        """Create basic information input group with brand buttons."""
        group = QGroupBox("Basic Information")
        group.setObjectName("inputGroup")
        layout = QVBoxLayout(group)

        form_layout = QFormLayout()
        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("Enter model/SKU (e.g., Dell Latitude 7420)")
        form_layout.addRow("Model/SKU:", self.model_input)

        layout.addLayout(form_layout)

        brand_widget = self._create_brand_selection()
        layout.addWidget(brand_widget)

        return group

    def _create_brand_selection(self):
        """Creates a widget with selectable brand buttons."""
        brand_widget = QWidget()
        layout = QHBoxLayout(brand_widget)
        layout.setContentsMargins(0, 10, 0, 0)

        self.brand_buttons = {}
        brands = self.calculator.get_available_options().get('brands', [])

        for brand in brands:
            btn = QPushButton(brand)
            btn.setCheckable(True)
            btn.setObjectName("brandButton")
            btn.clicked.connect(self._on_brand_selected)
            layout.addWidget(btn)
            self.brand_buttons[brand] = btn

        return brand_widget

    def _on_brand_selected(self):
        """Ensures only one brand button is selected at a time."""
        sender = self.sender()
        for brand, btn in self.brand_buttons.items():
            if btn is not sender:
                btn.setChecked(False)

    def _create_hardware_group(self):
        """Create hardware specifications input group"""
        group = QGroupBox("Hardware Specifications")
        group.setObjectName("inputGroup")
        layout = QFormLayout(group)
        layout.setVerticalSpacing(12)
        layout.setHorizontalSpacing(15)

        self.processor_combo = QComboBox()
        self.generation_combo = QComboBox()
        self.ram_combo = QComboBox()
        self.storage_combo = QComboBox()

        age_slider_widget = self._create_age_slider()

        layout.addRow("Processor Family:", self.processor_combo)
        layout.addRow("Generation:", self.generation_combo)
        layout.addRow("RAM (GB):", self.ram_combo)
        layout.addRow("Storage (GB):", self.storage_combo)
        layout.addRow("Age (Years):", age_slider_widget)

        return group

    def _create_age_slider(self):
        """Creates a slider for selecting the device age."""
        slider_widget = QWidget()
        layout = QHBoxLayout(slider_widget)
        layout.setContentsMargins(0, 0, 0, 0)

        self.age_slider = QSlider(Qt.Horizontal)
        self.age_slider.setRange(0, 6)
        self.age_slider.setValue(2)
        self.age_slider.setTickPosition(QSlider.TicksBelow)
        self.age_slider.setTickInterval(1)

        self.age_label = QLabel("2 Years")
        self.age_label.setMinimumWidth(60)

        self.age_slider.valueChanged.connect(lambda v: self.age_label.setText(f"{v} Years"))

        layout.addWidget(self.age_slider)
        layout.addWidget(self.age_label)

        return slider_widget

    def _create_condition_group(self):
        """Create condition assessment input group using button groups."""
        group = QGroupBox("Condition Assessment")
        group.setObjectName("inputGroup")
        layout = QFormLayout(group)
        layout.setVerticalSpacing(12)
        layout.setHorizontalSpacing(15)

        options = self.calculator.get_available_options()
        damage_options = self.calculator.damage_deductions

        condition_widget, self.condition_buttons = self._create_button_group(options['conditions'])
        dents_widget, self.dents_buttons = self._create_button_group(damage_options['dents'].keys())
        hinge_widget, self.hinge_buttons = self._create_button_group(damage_options['hinge_damage'].keys())

        layout.addRow("Overall Condition:", condition_widget)
        layout.addRow("Dents/Scratches:", dents_widget)
        layout.addRow("Hinge Condition:", hinge_widget)

        return group

    def _create_damage_group(self):
        """Create damage assessment input group using button groups."""
        group = QGroupBox("Detailed Assessment")
        group.setObjectName("inputGroup")
        layout = QFormLayout(group)
        layout.setVerticalSpacing(12)
        layout.setHorizontalSpacing(15)

        damage_options = self.calculator.damage_deductions

        display_widget, self.display_buttons = self._create_button_group(damage_options['display_damage'].keys())
        battery_widget, self.battery_buttons = self._create_button_group(damage_options['battery_condition'].keys())
        body_panel_widget, self.body_panel_buttons = self._create_button_group(damage_options['body_panel'].keys())
        trackpad_widget, self.trackpad_buttons = self._create_button_group(damage_options['trackpad'].keys())
        keyboard_widget, self.keyboard_buttons = self._create_button_group(damage_options['keyboard'].keys())

        layout.addRow("Display Condition:", display_widget)
        layout.addRow("Battery Condition:", battery_widget)
        layout.addRow("Body Panel:", body_panel_widget)
        layout.addRow("Trackpad:", trackpad_widget)
        layout.addRow("Keyboard:", keyboard_widget)

        return group

    def _create_button_group(self, items):
        """Helper to create a QHBoxLayout of checkable buttons."""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        button_group = {}
        for item in items:
            btn = QPushButton(item)
            btn.setCheckable(True)
            btn.setObjectName("optionButton")
            btn.clicked.connect(self._on_option_selected)
            layout.addWidget(btn)
            button_group[item] = btn

        return widget, button_group

    def _on_option_selected(self):
        """Handles single selection within a button group."""
        sender = self.sender()
        # Find which group the sender belongs to
        for group in [self.condition_buttons, self.dents_buttons, self.hinge_buttons,
                      self.display_buttons, self.battery_buttons, self.body_panel_buttons,
                      self.trackpad_buttons, self.keyboard_buttons]:
            if sender.text() in group:
                for btn in group.values():
                    if btn is not sender:
                        btn.setChecked(False)
                break

    def _create_results_panel(self, parent_splitter):
        """Create the new results and history panel."""
        results_widget = QWidget()
        results_layout = QVBoxLayout(results_widget)

        # New Pricing Results Group
        pricing_group = QGroupBox("Pricing Results")
        pricing_group.setObjectName("resultsGroup")
        pricing_layout = QVBoxLayout(pricing_group)

        self.estimated_price_label = QLabel("Estimated: ₹0 - ₹0")
        self.estimated_price_label.setObjectName("estimatedPriceLabel")
        self.estimated_price_label.setAlignment(Qt.AlignCenter)

        self.final_price_label = QLabel("₹0")
        self.final_price_label.setObjectName("finalPriceLabel")
        self.final_price_label.setAlignment(Qt.AlignCenter)

        self.score_label = QLabel("Score: 100/100")
        self.score_label.setObjectName("scoreLabel")
        self.score_label.setAlignment(Qt.AlignCenter)

        self.condition_summary_text = QTextEdit()
        self.condition_summary_text.setObjectName("detailsText")
        self.condition_summary_text.setReadOnly(True)

        pricing_layout.addWidget(self.estimated_price_label)
        pricing_layout.addWidget(self.final_price_label)
        pricing_layout.addWidget(self.score_label)
        pricing_layout.addWidget(self.condition_summary_text)

        results_layout.addWidget(pricing_group)

        # History Table
        history_group = QGroupBox("Pricing History")
        history_group.setObjectName("inputGroup")
        history_layout = QVBoxLayout(history_group)

        self.history_table = QTableWidget()
        self.history_table.setColumnCount(5)
        self.history_table.setHorizontalHeaderLabels(["Date", "Model", "CPU", "Condition", "Price"])

        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setSelectionBehavior(QTableWidget.SelectRows)

        history_layout.addWidget(self.history_table)

        # Add a button to clear history
        self.clear_history_button = QPushButton("Clear History")
        self.clear_history_button.setObjectName("secondaryButton")
        history_layout.addWidget(self.clear_history_button, 0, Qt.AlignRight)

        results_layout.addWidget(history_group)

        parent_splitter.addWidget(results_widget)

    def _apply_styles(self):
        """Apply a modern, consistent stylesheet for the new UI."""
        style = """
        QMainWindow {
            background-color: #f0f2f5;
            font-family: 'Segoe UI', Arial, sans-serif;
        }

        #sidebar {
            background-color: #2c3e50;
            color: white;
        }

        #sidebarTitle {
            font-size: 18px;
            font-weight: bold;
            padding: 15px;
            background-color: #34495e;
            text-align: center;
        }

        #navList {
            border: none;
            font-size: 14px;
        }

        #navList::item {
            padding: 12px 18px;
        }

        #navList::item:selected {
            background-color: #3498db;
            border-left: 3px solid #ffffff;
        }

        QGroupBox {
            font-weight: bold;
            font-size: 14px;
            border: 1px solid #dfe3e8;
            border-radius: 8px;
            margin-top: 1em;
            padding: 1.5em 1em 1em 1em;
            background-color: #ffffff;
        }

        QGroupBox::title {
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 15px;
            padding: 0 5px;
            color: #495057;
            background-color: #ffffff;
        }

        #resultsGroup {
            background: #ffffff;
        }

        #finalPriceLabel {
            font-size: 36px;
            font-weight: bold;
            color: #27ae60;
            padding: 5px;
        }

        #estimatedPriceLabel {
            font-size: 14px;
            color: #6c757d;
            padding-bottom: 8px;
        }

        #scoreLabel {
            font-size: 16px;
            font-weight: bold;
            color: #007bff;
            padding-bottom: 8px;
        }

        QLineEdit, QComboBox {
            border: 1px solid #ced4da;
            border-radius: 4px;
            padding: 8px;
            font-size: 14px;
            background-color: white;
        }

        QLineEdit:focus, QComboBox:focus {
            border: 1px solid #007bff;
        }

        #brandButton, #optionButton {
            padding: 8px 12px;
            font-size: 12px;
            border: 1px solid #ced4da;
            border-radius: 15px;
            background-color: #f8f9fa;
        }

        #brandButton:checked, #optionButton:checked {
            background-color: #007bff;
            color: white;
            border-color: #007bff;
        }

        QSlider::groove:horizontal {
            border: 1px solid #bbb;
            background: white;
            height: 10px;
            border-radius: 4px;
        }

        QSlider::handle:horizontal {
            background: #007bff;
            border: 1px solid #007bff;
            width: 18px;
            margin: -2px 0;
            border-radius: 9px;
        }
        """
        self.setStyleSheet(style)

    def _connect_signals(self):
        """Connect signals and slots"""
        self.calc_button.clicked.connect(self.calculate_price)
        self.reset_button.clicked.connect(self.reset_form)
        self.save_button.clicked.connect(self.save_to_history)
        self.export_button.clicked.connect(self.export_to_csv)
        self.clear_history_button.clicked.connect(self._clear_history)

        self.nav_list.currentRowChanged.connect(self.content_stack.setCurrentIndex)

        # Connect processor change to update generations
        self.processor_combo.currentTextChanged.connect(self.update_generations)

    def _populate_dropdowns(self):
        """Populate all dropdown menus with data from the calculator."""
        self.nav_list.setCurrentRow(0)
        options = self.calculator.get_available_options()

        if not options['processors']:
            QMessageBox.warning(self, "No Pricing Data", "Could not load any pricing data. Please check your CSV file.")
            return

        # Helper to populate and set default
        def populate_combo(combo, items, default=None):
            combo.addItems(items)
            if default and default in items:
                combo.setCurrentText(default)

        # Set default brand
        if 'Dell' in self.brand_buttons:
            self.brand_buttons['Dell'].setChecked(True)

        populate_combo(self.processor_combo, options['processors'], 'i5')

        ram_items = ["No RAM"] + [f"{ram} GB" for ram in options['ram_gb'] if ram > 0]
        populate_combo(self.ram_combo, ram_items, "8 GB")

        storage_items = ["No SSD/HDD"] + [f"{ssd} GB" for ssd in options['ssd_gb'] if ssd > 0]
        populate_combo(self.storage_combo, storage_items, "256 GB")

        # Set default button selections
        if 'Good' in self.condition_buttons:
            self.condition_buttons['Good'].setChecked(True)
        if 'None' in self.dents_buttons:
            self.dents_buttons['None'].setChecked(True)
        if 'Perfect' in self.hinge_buttons:
            self.hinge_buttons['Perfect'].setChecked(True)
        if 'Perfect' in self.display_buttons:
            self.display_buttons['Perfect'].setChecked(True)
        if 'Good (60-79%)' in self.battery_buttons:
            self.battery_buttons['Good (60-79%)'].setChecked(True)
        if 'Not Damaged' in self.body_panel_buttons:
            self.body_panel_buttons['Not Damaged'].setChecked(True)
        if 'Working' in self.trackpad_buttons:
            self.trackpad_buttons['Working'].setChecked(True)
        if 'Working' in self.keyboard_buttons:
            self.keyboard_buttons['Working'].setChecked(True)

        self.update_generations()
        self.refresh_history_table()

    @pyqtSlot()
    def update_generations(self):
        """Update generation dropdown based on selected processor (your exact logic)"""
        current_processor = self.processor_combo.currentText()
        if not current_processor:
            return

        gens = sorted({gen for (f, gen, _, _) in self.calculator.base_pricing.keys() if f == current_processor},
                        key=lambda g: int(g.rstrip('stndrdth')) if g.rstrip('stndrdth').isdigit() else g)

        self.generation_combo.clear()
        self.generation_combo.addItems(gens)
        if gens:
            self.generation_combo.setCurrentText(gens[-1])

    def _get_selected_button(self, button_group):
        """Returns the text of the selected button in a group, or a default."""
        for text, btn in button_group.items():
            if btn.isChecked():
                return text
        return next(iter(button_group)) # Return first item as default

    @pyqtSlot()
    def calculate_price(self):
        """Calculate buyback price and update the UI."""
        try:
            ram_text = self.ram_combo.currentText()
            storage_text = self.storage_combo.currentText()

            ram_value = 0 if "No RAM" in ram_text else int(''.join(filter(str.isdigit, ram_text)))
            storage_value = 0 if "No SSD" in storage_text else int(''.join(filter(str.isdigit, storage_text)))

            params = {
                'processor_family': self.processor_combo.currentText(),
                'generation': self.generation_combo.currentText(),
                'ram_gb': ram_value,
                'ssd_gb': storage_value,
                'brand': self._get_selected_button(self.brand_buttons),
                'overall_condition': self._get_selected_button(self.condition_buttons),
                'age_years': self.age_slider.value(),
                'dents': self._get_selected_button(self.dents_buttons),
                'hinge_damage': self._get_selected_button(self.hinge_buttons),
                'display_damage': self._get_selected_button(self.display_buttons),
                'battery_condition': self._get_selected_button(self.battery_buttons),
                'body_panel': self._get_selected_button(self.body_panel_buttons),
                'trackpad': self._get_selected_button(self.trackpad_buttons),
                'keyboard': self._get_selected_button(self.keyboard_buttons)
            }

            if not all([params['processor_family'], params['generation'], params['brand']]):
                QMessageBox.warning(self, "Missing Information", "Please select a Processor, Generation, and Brand.")
                return

            result = self.calculator.calculate_buyback_price(**params)

            if 'error' in result:
                QMessageBox.critical(self, "Calculation Error", result['error'])
                return

            price = result['final_buyback_price']
            score = result['score']
            self.final_price_label.setText(f"₹{price:,}")
            self.estimated_price_label.setText(f"Estimated: ₹{int(price*0.9):,} - ₹{int(price*1.1):,}")
            self.score_label.setText(f"Score: {score}/100")

            details = (
                f"Model: {self.model_input.text() or 'N/A'}\n"
                f"Brand: {params['brand']} | Age: {params['age_years']} years\n"
                f"CPU: {params['processor_family']} {params['generation']}\n"
                f"RAM: {ram_text} | Storage: {storage_text}\n"
                f"Condition: {params['overall_condition']}\n"
            )
            self.condition_summary_text.setPlainText(details)

            self.current_result = {
                'timestamp': datetime.now().isoformat(),
                'model': self.model_input.text(),
                'params': params,
                'price': price
            }

            self.save_to_history(silent=True)

        except Exception as e:
            QMessageBox.critical(self, "An Unexpected Error Occurred", str(e))

    @pyqtSlot()
    def save_to_history(self, silent=False):
        """Save current calculation to history (your exact logic)"""
        if not self.current_result:
            if not silent:
                QMessageBox.information(self, "Info", "Calculate a price first")
            return

        # Check if this result is already in history (avoid duplicates)
        is_duplicate = any(
            item['model'] == self.current_result['model'] and
            item['price'] == self.current_result['price'] and
            all(item['params'][key] == self.current_result['params'][key]
                for key in ['processor_family', 'generation', 'ram_gb', 'ssd_gb'])
            for item in self.history[-5:]  # Check last 5 entries for duplicates
        )

        if not is_duplicate:
            self.history.append(self.current_result)
            self._save_history()
            self.refresh_history_table()
            if not silent:
                QMessageBox.information(self, "Saved", "Result added to history")
        elif not silent:
            QMessageBox.information(self, "Info", "Similar result already exists in history")

    @pyqtSlot()
    def export_to_csv(self):
        """Export history to CSV file (your exact logic with enhanced file handling)"""
        if not self.history:
            QMessageBox.information(self, "Info", "Nothing to export")
            return

        # Default to data directory
        default_path = os.path.join(get_data_directory(),
                                    f"itad_pricing_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")

        filename, _ = QFileDialog.getSaveFileName(
            self, "Export CSV", default_path, "CSV Files (*.csv)"
        )

        if not filename:
            return

        try:
            with open(filename, 'w', newline='', encoding='utf8') as f:
                writer = csv.writer(f)
                writer.writerow(['Date', 'Model', 'Brand', 'CPU', 'Gen', 'RAM', 'Storage',
                                'Condition', 'Price'])

                for item in self.history:
                    p = item['params']
                    writer.writerow([
                        datetime.fromisoformat(item['timestamp']).strftime('%Y-%m-%d %H:%M'),
                        item['model'], p['brand'], p['processor_family'],
                        p['generation'], p['ram_gb'], p['ssd_gb'],
                        p['overall_condition'], item['price']
                    ])

            QMessageBox.information(self, "Exported", f"Data saved to {filename}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Failed to export: {str(e)}")

    @pyqtSlot()
    def reset_form(self):
        """Reset all form fields to default values."""
        self.model_input.clear()

        # Reset brand buttons
        for btn in self.brand_buttons.values():
            btn.setChecked(False)
        if 'Dell' in self.brand_buttons:
            self.brand_buttons['Dell'].setChecked(True)

        # Reset processor and generation
        if self.processor_combo.count() > 0: self.processor_combo.setCurrentIndex(0)
        self.update_generations()

        # Reset RAM and Storage
        if self.ram_combo.findText("8 GB") != -1: self.ram_combo.setCurrentText("8 GB")
        if self.storage_combo.findText("256 GB") != -1: self.storage_combo.setCurrentText("256 GB")

        # Reset age slider
        self.age_slider.setValue(2)

        # Reset all option button groups
        def reset_button_group(group, default):
            for btn in group.values():
                btn.setChecked(False)
            if default in group:
                group[default].setChecked(True)

        reset_button_group(self.condition_buttons, 'Good')
        reset_button_group(self.dents_buttons, 'None')
        reset_button_group(self.hinge_buttons, 'Perfect')
        reset_button_group(self.display_buttons, 'Perfect')
        reset_button_group(self.battery_buttons, 'Good (60-79%)')
        reset_button_group(self.body_panel_buttons, 'Not Damaged')
        reset_button_group(self.trackpad_buttons, 'Working')
        reset_button_group(self.keyboard_buttons, 'Working')

        self.final_price_label.setText("₹0")
        self.estimated_price_label.setText("Estimated: ₹0 - ₹0")
        self.score_label.setText("Score: 100/100")
        self.condition_summary_text.clear()
        self.current_result = None

    def _clear_history(self):
        """Clear the pricing history."""
        reply = QMessageBox.question(self, 'Clear History',
                                     "Are you sure you want to clear the entire history?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)

        if reply == QMessageBox.Yes:
            self.history = []
            self._save_history()
            self.refresh_history_table()

    def refresh_history_table(self):
        """Refresh the history table with current data (your exact logic)"""
        self.history_table.setRowCount(len(self.history))

        for row, item in enumerate(reversed(self.history)):
            dt = datetime.fromisoformat(item['timestamp']).strftime('%Y-%m-%d %H:%M')
            proc = f"{item['params']['processor_family']} {item['params']['generation']}"

            self.history_table.setItem(row, 0, QTableWidgetItem(dt))
            self.history_table.setItem(row, 1, QTableWidgetItem(item['model'] or '-'))
            self.history_table.setItem(row, 2, QTableWidgetItem(proc))
            self.history_table.setItem(row, 3, QTableWidgetItem(item['params']['overall_condition']))

            price_item = QTableWidgetItem(f"₹{item['price']:,}")
            price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.history_table.setItem(row, 4, price_item)

    def _load_history(self):
        """Load pricing history from JSON file (your exact logic with enhanced error handling)"""
        try:
            if os.path.exists(self.history_file):
                with open(self.history_file, 'r') as f:
                    data = json.load(f)
                    # Ensure we return a list even if corrupted data
                    return data if isinstance(data, list) else []
            else:
                print(f"[INFO] History file not found: {self.history_file}")
                return []
        except Exception as e:
            print(f"[WARNING] Error loading history: {e}")
            return []

    def _save_history(self):
        """Save pricing history to JSON file (your exact logic with enhanced error handling)"""
        try:
            with open(self.history_file, 'w') as f:
                json.dump(self.history, f, indent=2)
        except Exception as e:
            QMessageBox.warning(self, "Save Warning", f"Could not save history: {str(e)}")

# ===============================================================================
# APPLICATION ENTRY POINT
# ===============================================================================

def main():
    """Main application entry point"""
    app = QApplication(sys.argv)

    app.setApplicationName("ITAD Pricing Calculator")
    app.setApplicationVersion("1.2.0") # Updated version
    app.setOrganizationName("ITAD Solutions")

    font = QFont("Segoe UI", 10)
    app.setFont(font)

    try:
        window = ITADPricingApp()
        window.show()
        sys.exit(app.exec_())
    except Exception as e:
        QMessageBox.critical(None, "Application Startup Error",
                             f"An unexpected error occurred: {e}\n\nPlease check your configuration files and try again.")
        sys.exit(1)

if __name__ == '__main__':
    main()