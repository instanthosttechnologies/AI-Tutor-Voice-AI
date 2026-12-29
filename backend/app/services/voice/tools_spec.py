"""Amazon Nova Sonic Tool Specifications for JAI AI Technical Voice Tutor."""

JAI_TUTOR_TOOL_SPECS = [
    {
        "toolSpec": {
            "name": "get_available_products",
            "description": "List JAI products in approved sequence: TMS, TAS, TA.",
            "inputSchema": {"json": {"type": "object", "properties": {}}},
        }
    },
    {
        "toolSpec": {
            "name": "get_product_topics",
            "description": "Get available technical handbook topics for a product (TMS, TAS, or TA).",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {"product_code": {"type": "string", "enum": ["TMS", "TAS", "TA"]}},
                    "required": ["product_code"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_topic_details",
            "description": "Retrieve verified handbook Do's, Don'ts, greasing points, or procedures for a product and topic.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "product_code": {"type": "string", "enum": ["TMS", "TAS", "TA"]},
                        "topic_slug": {"type": "string"},
                        "category": {"type": "string"},
                    },
                    "required": ["product_code", "topic_slug"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_maintenance_schedule",
            "description": "Retrieve structured preventive maintenance schedules and check points with optional interval filter.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "product_code": {"type": "string", "enum": ["TMS", "TAS", "TA"]},
                        "interval_code": {"type": "string"},
                        "schedule_type": {"type": "string"},
                    },
                    "required": ["product_code"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_torque_specification",
            "description": "Retrieve exact tightening torque values and units (Nm) plus conflict flags for a product.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "product_code": {"type": "string", "enum": ["TMS", "TAS", "TA"]},
                        "component_query": {"type": "string"},
                    },
                    "required": ["product_code"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_part_information",
            "description": "Retrieve exploded-view parts descriptions for TMS Tandem/Tridem, TAS Lift Module, or TA ABS Axle.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "product_code": {"type": "string", "enum": ["TMS", "TAS", "TA"]},
                        "part_query": {"type": "string"},
                        "variant": {"type": "string"},
                    },
                    "required": ["product_code"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_warranty_details",
            "description": "Retrieve verified warranty periods, exclusions, and terms for TMS, TAS, or TA.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "product_code": {"type": "string", "enum": ["TMS", "TAS", "TA"]},
                        "item_query": {"type": "string"},
                    },
                    "required": ["product_code"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "search_service_centres",
            "description": "Search JAI Authorised Service Centres by city, region, or state code.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {"city_or_region": {"type": "string"}},
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "search_technical_knowledge",
            "description": "Execute Hybrid RAG search across the JAI Trailer Handbook in English or Hindi.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "product_code": {"type": "string"},
                        "topic_slug": {"type": "string"},
                        "top_k": {"type": "integer"},
                    },
                    "required": ["query"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_related_source_information",
            "description": "Fetch additional handbook chunks referencing the same printed page.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {"printed_page": {"type": "string"}},
                    "required": ["printed_page"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "get_training_question",
            "description": "Fetch a handbook-grounded interactive assessment question.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "product_code": {"type": "string"},
                        "topic_slug": {"type": "string"},
                    },
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "evaluate_training_answer",
            "description": "Evaluate a learner's answer to an assessment question and record progress.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string"},
                        "question_id": {"type": "integer"},
                        "user_answer": {"type": "string"},
                        "language": {"type": "string"},
                    },
                    "required": ["session_id", "question_id", "user_answer"],
                }
            },
        }
    },
]
