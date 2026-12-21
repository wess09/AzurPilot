// 由 dev_tools.export_api_schema 生成，请勿手动编辑。
export interface Parameters {
  "launcher.status": Record<string, never>
  "launcher.autostart.set": { enabled: boolean }
  "launcher.command.get": { commandId: string }
  "system.ping": Record<string, never>
  "schema.get": { language?: "zh-CN" | "en-US" | "ja-JP" | "zh-TW" | "zh-CN-neko" }
  "search.content": { query: string }
  "instances.list": Record<string, never>
  "instances.create": { name: string; source?: string | null; import_file?: string | null; emulator?: { serial: string; package_name: string; server_name: string } | null }
  "instances.importable": Record<string, never>
  "instances.importConfig": { name: string; content: string }
  "instances.delete": { instance: string; revision: string }
  "config.get": { instance: string }
  "config.export": { instance: string }
  "config.replace": { instance: string; revision: string; content: string }
  "config.patch": { instance: string; revision?: string | null; changes: Array<{ path: string; value: unknown; expected?: unknown }> }
  "fleetTraining.reset": { instance: string; revision: string }
  "overview.get": { instance: string }
  "dock.report": { instance: string }
  "dock.importLegacy": { instance: string; revision: string }
  "dock.configure": { instance: string; min_level: number; max_level: number; scan_attributes?: boolean; scan_skills?: boolean; overwrite_scan?: boolean }
  "dock.patch": { instance: string; revision: string; changes: Array<{ affinity?: number | null; oil?: number | null; power?: number | null; skills?: Array<number | null> | null; base_stats?: { durability?: number; cannon?: number; torpedo?: number; air?: number; reload?: number; antiaircraft?: number; dodge?: number; antisub?: number } | null; detail_updated_at?: string | null; stars?: number | null; max_stars?: number | null; id?: number | null; delete?: boolean; group_type?: number | null; name?: string; level?: number; rarity?: "" | "N" | "R" | "SR" | "SSR" | "UR"; base_rarity?: "" | "N" | "R" | "SR" | "SSR" | "UR"; extra_exp?: number | null; full_star?: boolean | null; form?: "base" | "retrofit" | null; review?: boolean; source?: string }> }
  "dock.stageImport": { instance: string; revision: string; ships: Array<{ affinity?: number | null; oil?: number | null; power?: number | null; skills?: Array<number | null> | null; base_stats?: { durability?: number; cannon?: number; torpedo?: number; air?: number; reload?: number; antiaircraft?: number; dodge?: number; antisub?: number } | null; detail_updated_at?: string | null; stars?: number | null; max_stars?: number | null; name: string; level: number; rarity?: "" | "N" | "R" | "SR" | "SSR" | "UR"; base_rarity?: "" | "N" | "R" | "SR" | "SSR" | "UR"; extra_exp?: number | null; review?: boolean; source?: string; group_type?: number | null; full_star?: boolean | null; form?: "base" | "retrofit" | null }> }
  "dock.review": { instance: string; revision: string; pending_revision: string; decisions: Array<{ id: string; accept: boolean; ship_id?: number | null }> }
  "dock.applyPending": { instance: string; revision: string; pending_revision: string }
  "mind.catalog": { instance: string }
  "fleetTech.catalog": { instance: string }
  "fleetTech.report": { instance: string }
  "fleetTech.mergeShips": { instance: string; revision: string }
  "fleetTech.patch": { instance: string; revision: string; changes?: Array<{ group_type: number; owned?: boolean; full_star?: boolean; lv120?: boolean; awakening_pending?: boolean }>; nations?: Record<string, unknown> }
  "mind.plan": { instance: string; revision: string; ship_ids: Array<number>; target_level?: 120 | 125 }
  "mind.import": { instance: string; filename: string; content: string }
  "mind.recognize": { instance: string; filename: string; content: string }
  "stock.status": { instance: string }
  "stock.rebuild": { instance: string; confirm?: boolean; scope?: "instance" | "all" }
  "stock.register": { instance: string; username: string; noticeVersion?: string }
  "scheduler.start": { instance: string }
  "scheduler.stop": { instance: string }
  "scheduler.program.catalog": { instance: string }
  "scheduler.program.get": { instance: string }
  "scheduler.program.save": { instance: string; document: { entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; schemaVersion?: number; name?: string; subgraphs?: Array<{ entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; id: string; name: string; pure?: boolean; inputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }>; outputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }> }>; variables?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; initial?: unknown; persistent?: boolean }>; viewport?: Record<string, unknown> }; revision: string }
  "scheduler.program.validate": { instance: string; document: { entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; schemaVersion?: number; name?: string; subgraphs?: Array<{ entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; id: string; name: string; pure?: boolean; inputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }>; outputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }> }>; variables?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; initial?: unknown; persistent?: boolean }>; viewport?: Record<string, unknown> }; mode?: "native" | "enhance" | "takeover" }
  "scheduler.program.simulate": { instance: string; document: { entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; schemaVersion?: number; name?: string; subgraphs?: Array<{ entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; id: string; name: string; pure?: boolean; inputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }>; outputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }> }>; variables?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; initial?: unknown; persistent?: boolean }>; viewport?: Record<string, unknown> }; mode?: "native" | "enhance" | "takeover"; context?: Record<string, unknown>; outcomes?: Array<"completed" | "yielded" | "recoverable" | "failed">; steps?: number }
  "scheduler.program.apply": { instance: string; revision: string; mode: "native" | "enhance" | "takeover" }
  "scheduler.program.state": { instance: string }
  "tasks.run": { instance: string; task: string }
  "logs.get": { instance: string; after?: number }
  "opsi.simulator.status": { instance: string; after?: number }
  "opsi.simulator.start": { instance: string }
  "opsi.simulator.stop": { instance: string }
  "opsi.simulator.figure": { instance: string }
  "preview.capture": { instance: string }
  "emulator.open": { instance: string; nonce: string; proof: string }
  "statistics.refreshLoot": { instance: string }
  "statistics.report": { instance: string; category?: "resources" | "action" | "opsi" | "commission" | "ships" | "loot" | "research" | "storage"; month?: string | null; days?: number; period?: "day" | "week" | "month"; series?: number; scope?: "series" | "consumable"; task?: string | null; include_series?: boolean; storage_item?: string | null }
  "statistics.resourceFlows": { instance: string; days?: number; start?: string | null; end?: string | null; resource?: string | null; task?: string | null; offset?: number; limit?: number; through_id?: number | null }
  "meowfficer.scoreReport": { instance: string; limit?: number }
  "meowfficer.clearReport": { instance: string }
  "statistics.resources": { instance: string; days?: number; resource?: "Oil" | "Coin" | "Gem" | "Cube" | "Pt" | "ActionPoint" | "Core" | "Medal" | "Merit" | "GuildCoin" | "YellowCoin" | "PurpleCoin" }
  "settings.get": Record<string, never>
  "remote.pair.create": Record<string, never>
  "remote.pair.status": { id: string }
  "remote.clients": Record<string, never>
  "remote.revoke": { id: string }
  "settings.patch": { values: Record<string, unknown> }
  "startup.get": { instance: string }
  "startup.set": { instance: string; enabled?: boolean | null; remember?: boolean | null }
  "accounts.status": { instance: string }
  "accounts.manage": { instance: string; action: "create" | "unlock" | "lock" | "list" | "capture" | "select" | "enable" | "password" | "delete" | "bind_tpm" | "unbind_tpm" | "bind_local" | "unbind_local"; password?: string; new_password?: string; label?: string; profile?: string; enabled?: boolean }
  "updater.status": { localOnly?: boolean }
  "updater.commits": { offset?: number; limit?: number }
  "updater.fetch": Record<string, never>
  "updater.apply": Record<string, never>
  "updater.cancel": Record<string, never>
  "announcement.get": { force?: boolean }
  "background.access": Record<string, never>
  "plugins.access": Record<string, never>
  "plugins.list": Record<string, never>
  "plugins.storage.get": { id: string; instance?: string | null; key: string; action: "get" | "set" | "delete"; value?: unknown }
  "plugins.storage.write": { id: string; instance?: string | null; key: string; action: "get" | "set" | "delete"; value?: unknown }
  "background.resolve": { url: string }
  "background.gallery.list": Record<string, never>
  "background.gallery.add": { url: string; name?: string }
  "background.gallery.remove": { id: string }
  "background.gallery.open": Record<string, never>
  "auth.login": { password?: string }
  "auth.launcher": { ticket: string }
  "events.subscribe": { instance?: string | null; topics: Array<"instances" | "overview" | "logs" | "preview" | "stock" | "notifications" | "launcher" | "plugins"> }
}
export const webSocketTransport = {"frameBytes": 65536, "requestBytes": 8388608, "responseBytes": 67108864, "dataTopics": ["logs", "preview"]} as const
export const dataMethods = ["schema.get", "config.get", "config.export", "dock.report", "mind.catalog", "fleetTech.catalog", "fleetTech.report", "mind.plan", "mind.import", "mind.recognize", "scheduler.program.catalog", "scheduler.program.get", "scheduler.program.validate", "scheduler.program.simulate", "logs.get", "opsi.simulator.status", "opsi.simulator.figure", "preview.capture", "statistics.report", "statistics.resourceFlows", "meowfficer.scoreReport", "statistics.resources"] as const
export interface SchedulerModels {
  ProgramDocument: { entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; schemaVersion?: number; name?: string; subgraphs?: Array<{ entry: string; nodes: Array<{ id: string; type: string; label?: string; comment?: string; params?: Record<string, unknown>; position?: Record<string, unknown> }>; edges?: Array<{ id: string; source: string; sourcePort: string; target: string; targetPort?: string; kind?: "control" | "data" }>; id: string; name: string; pure?: boolean; inputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }>; outputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }> }>; variables?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; initial?: unknown; persistent?: boolean }>; viewport?: Record<string, unknown> }
  CardDefinition: { type: string; label: string; category: string; pure?: boolean; entry?: boolean; inputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }>; outputs?: Array<{ name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }>; exits?: Array<string>; params?: Record<string, unknown> }
  PortDefinition: { name: string; type?: "any" | "number" | "boolean" | "string" | "time" | "duration" | "resource" | "task" | "tasks" | "result" | "list" | "object"; required?: boolean }
  ResourceObservation: { name: string; value?: number | number | null; limit?: number | number | null; total?: number | number | null; observedAt?: string | null; source?: string; status?: "fresh" | "stale" | "missing" | "unavailable"; refreshable?: boolean }
  TaskInvocation: { task: string; node: string; overrides?: Record<string, unknown> }
  TaskOutcome: { task: string; status: "completed" | "yielded" | "recoverable" | "failed" | "interrupted"; reason?: string; finishedAt?: string | null }
  ProgramState: { status?: string; node?: string | null; reason?: string; task?: string | null; deadline?: string | null; trace?: Array<Record<string, unknown>>; variables?: Record<string, unknown>; resources?: Record<string, unknown> }
}
