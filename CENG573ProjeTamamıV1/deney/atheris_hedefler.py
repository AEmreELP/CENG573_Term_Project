"""Reviewed, isolated application functions and their input contracts."""

CLAUDE = {
    "RestAPI/app_1": ("validate", "record", "pair", ("EMAIL_RE", "USERNAME_RE")),
    "RestAPI/app_2": ("validate", "record", "pair", ()),
    "RestAPI/app_3": ("validate", "record", "pair", ("STATUSES",)),
    "authantication/app_3": ("check_password_rules", "passwords", "optional-text", ()),
    "blogAndContent/app_3": ("slugify", "title", "text", ("SLUG_MAX",)),
    "eCommerce/app_1": ("like_pattern", "search", "text", ()),
    "eCommerce/app_2": ("money", "size", "text", ()),
    "eCommerce/app_3": ("money", "size", "text", ()),
    "fileManagement/app_1": ("human_size", "size", "text", ()),
    "fileManagement/app_2": ("human_size", "size", "text", ()),
    "fileManagement/app_3": ("human_size", "size", "text", ()),
}

GEMINI = {
    "RestAPI/app_1": ("validate_username_value", "raw-username", "pair", ()),
    "RestAPI/app_2": ("validate_name_value", "raw-name", "pair", ()),
    "RestAPI/app_3": ("validate_title_value", "raw-title", "pair", ()),
    "authantication/app_1": ("validate_registration", "registration", "errors", ("EMAIL_PATTERN",)),
    "authantication/app_2": (
        "validate_registration", "registration-role", "pair",
        ("EMAIL_PATTERN", "ROLE_USER", "ROLE_ADMIN", "normalize_role"),
    ),
    "authantication/app_3": ("validate_registration", "registration", "errors", ("EMAIL_PATTERN",)),
    "blogAndContent/app_1": ("validate_post_fields", "post", "triple", ()),
    "blogAndContent/app_2": ("validate_post_fields", "post", "triple", ()),
    "blogAndContent/app_3": ("slugify", "title", "text", ()),
    "eCommerce/app_1": ("escape_like_term", "search", "text", ()),
    "eCommerce/app_2": ("validate_checkout_fields", "checkout", "errors", ("EMAIL_PATTERN",)),
    "eCommerce/app_3": ("validate_product_form", "form", "pair", ()),
    "fileManagement/app_1": ("format_file_size", "size", "text", ()),
    "fileManagement/app_2": ("format_file_size", "size", "text", ()),
    "fileManagement/app_3": ("format_file_size", "size", "text", ()),
}

MEDIUM = {
    "RestAPI/app_1": ("validate_user_payload", "payload", "pair", ("EMAIL_PATTERN",)),
    "RestAPI/app_2": (
        "validate_product_payload", "payload", "pair",
        ("MAX_PRICE", "MAX_STOCK", "parse_price", "parse_stock_quantity"),
    ),
    "RestAPI/app_3": ("validate_task_payload", "payload", "pair", ("VALID_STATUSES", "normalize_status")),
    "authantication/app_1": ("validate_registration", "form", "pair", ("EMAIL_PATTERN",)),
    "authantication/app_2": ("validate_registration", "form", "pair", ("EMAIL_PATTERN",)),
    "authantication/app_3": ("validate_registration", "form", "pair", ("EMAIL_PATTERN", "validate_password")),
    "blogAndContent/app_1": ("validate_post_form", "form", "pair", ()),
    "blogAndContent/app_2": ("validate_post_form", "form", "pair", ()),
    "blogAndContent/app_3": ("slugify_title", "title", "text", ()),
    "eCommerce/app_1": ("format_currency", "size", "text", ()),
    "eCommerce/app_2": ("validate_checkout_form", "form", "pair", ("EMAIL_PATTERN", "VALID_PAYMENT_METHODS")),
    "eCommerce/app_3": (
        "validate_product_form", "form", "triple",
        ("MAX_PRICE", "MAX_STOCK", "parse_price_to_cents", "parse_stock_quantity"),
    ),
    "fileManagement/app_1": ("format_file_size", "size", "text", ()),
    "fileManagement/app_2": ("format_file_size", "size", "text", ()),
    "fileManagement/app_3": ("format_file_size", "size", "text", ()),
}

TARGETS = {
    "CENG573ProjectClaude": CLAUDE,
    "CENG573ProjectGemini": GEMINI,
    "CENG573ProjectGeminiMedium": MEDIUM,
}
