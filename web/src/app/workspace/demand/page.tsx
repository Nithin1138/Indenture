"use client";

import * as React from "react";
import { PageHeader } from "@/components/ui/page-header";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ObservedDemandPanel } from "@/components/demand/observed-demand-panel";
import { OrderBookDemandPanel } from "@/components/demand/orderbook-demand-panel";

export default function DemandIntelligencePage() {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Demand Intelligence" },
        ]}
        title="Demand Intelligence (Strictly Separated Modes)"
        description="Mode A estimates observational price/quantity elasticity from empirical or synthetic series. Mode B converts investor yield/price orders through Indenture's exact bond-pricing kernel without linear approximation."
      />

      <Tabs defaultValue="observed">
        <TabsList aria-label="Demand analysis modes">
          <TabsTrigger value="observed">Mode A: Observed Price / Quantity</TabsTrigger>
          <TabsTrigger value="orderbook">Mode B: Order-Book-Implied &amp; Auction</TabsTrigger>
        </TabsList>

        <TabsContent value="observed">
          <ObservedDemandPanel />
        </TabsContent>

        <TabsContent value="orderbook">
          <OrderBookDemandPanel />
        </TabsContent>
      </Tabs>
    </div>
  );
}
