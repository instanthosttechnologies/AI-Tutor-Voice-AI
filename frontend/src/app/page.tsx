"use client";

import React from "react";
import { TutorConversationWorkspace } from "@/avatar3d/components/TutorConversationWorkspace";

/**
 * Direct customer-facing entry point (http://localhost:3005/).
 * Zero login page, zero registration screen, zero preview-route requirement.
 */
export default function JaiTutorPage() {
  return <TutorConversationWorkspace />;
}
