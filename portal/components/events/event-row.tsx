import {
  ArrowRightCircle,
  FileEdit,
  FileSearch,
  Globe,
  HandMetal,
  Bot,
  Terminal,
  AlertCircle,
  CheckCircle2,
  GitPullRequest,
  Code2,
} from "lucide-react";
import type { EventEnvelope } from "@/lib/api/types";
import { formatTimestamp } from "@/lib/utils";
import { BashActionView } from "./action-renderers/bash";
import { CreatePRActionView } from "./action-renderers/create-pr";
import { GenericPayloadView } from "./action-renderers/generic";
import { HumanInterventionActionView } from "./action-renderers/human-intervention";
import { ReadFileActionView } from "./action-renderers/read-file";
import { WriteFileActionView } from "./action-renderers/write-file";
import { BashObservationView } from "./observation-renderers/bash";
import { ErrorObservationView } from "./observation-renderers/error";

const ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  BashAction: Terminal,
  WriteFileAction: FileEdit,
  ReadFileAction: FileSearch,
  BrowseAction: Globe,
  IPythonAction: Code2,
  AgentDelegateAction: Bot,
  HumanInterventionAction: HandMetal,
  CreatePRAction: GitPullRequest,
  BashObservation: Terminal,
  FileWriteObservation: FileEdit,
  FileReadObservation: FileSearch,
  BrowserObservation: Globe,
  ErrorObservation: AlertCircle,
  CIObservation: CheckCircle2,
  DelegationObservation: Bot,
};

export function EventRow({ event }: { event: EventEnvelope }) {
  const Icon = ICONS[event.type_name] ?? ArrowRightCircle;
  const isAction = event.kind === "action";

  return (
    <div className="flex gap-3 py-3 px-4 border-b border-border">
      <div className="flex flex-col items-center">
        <div
          className={`h-7 w-7 rounded-full flex items-center justify-center shrink-0 ${
            isAction
              ? "bg-blue-50 text-blue-700 border border-blue-200"
              : "bg-slate-100 text-slate-700 border border-slate-200"
          }`}
        >
          <Icon className="h-3.5 w-3.5" />
        </div>
        <span className="text-[10px] text-muted-foreground mt-1">#{event.seq}</span>
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-baseline justify-between gap-2 mb-1">
          <span className="text-xs font-semibold">{event.type_name}</span>
          <span className="text-[10px] text-muted-foreground">
            {formatTimestamp(event.timestamp)}
          </span>
        </div>
        <EventPayload event={event} />
      </div>
    </div>
  );
}

function EventPayload({ event }: { event: EventEnvelope }) {
  switch (event.type_name) {
    case "BashAction":
      return <BashActionView payload={event.payload} />;
    case "WriteFileAction":
      return <WriteFileActionView payload={event.payload} />;
    case "ReadFileAction":
      return <ReadFileActionView payload={event.payload} />;
    case "HumanInterventionAction":
      return <HumanInterventionActionView payload={event.payload} />;
    case "CreatePRAction":
      return <CreatePRActionView payload={event.payload} />;
    case "BashObservation":
      return <BashObservationView payload={event.payload} />;
    case "ErrorObservation":
      return <ErrorObservationView payload={event.payload} />;
    default:
      return <GenericPayloadView payload={event.payload} />;
  }
}
