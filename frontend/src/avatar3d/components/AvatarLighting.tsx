"use client";

import React from "react";

/**
 * Lightweight studio 3-point lighting optimized for desktop & mobile browsers.
 */
export function AvatarLighting() {
  return (
    <>
      <ambientLight intensity={0.62} />
      <directionalLight position={[2.2, 3.0, 3.5]} intensity={1.15} color="#fff7ed" />
      <directionalLight position={[-2.5, 1.4, 1.5]} intensity={0.55} color="#bae6fd" />
      <directionalLight position={[0, 2.0, -3.0]} intensity={0.65} color="#38bdf8" />
    </>
  );
}
