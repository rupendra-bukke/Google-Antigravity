"use client";

import DataAIPulsePanel from "../components/DataAIPulsePanel";
import PageHeader from "../components/PageHeader";

export default function DataAIPulsePage() {
    return (
        <div className="page-shell">
            <PageHeader
                module="Data & AI Pulse"
                title="Weekly learning strategy check"
                description="AI and data-platform news checked against your skills, work project and learning roadmap, ending in a clear change or no-change decision. A new report every Monday."
            />
            <DataAIPulsePanel variant="page" />
        </div>
    );
}
