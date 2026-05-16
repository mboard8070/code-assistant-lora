<script setup lang="ts">
import { computed, nextTick, reactive, ref } from 'vue'

type AgentStatus = 'idle' | 'queued' | 'running' | 'blocked' | 'done'
type ReviewerMode = 'local' | 'cloud'
type ReviewVerdict = 'approve' | 'revise' | 'block' | 'invalid'

interface ReviewSummary {
  verdict: ReviewVerdict
  findings: string[]
  missing_checks: string[]
  suggested_fix: string
}

interface Agent {
  id: string
  title: string
  role: string
  command: string
  status: AgentStatus
  lines: string[]
  review: ReviewSummary | null
}

const agentSeeds: Omit<Agent, 'status' | 'lines' | 'review'>[] = [
  {
    id: 'codex',
    title: 'Codex',
    role: 'Interactive coding agent and integration lead',
    command: 'codex agent endpoint',
  },
  {
    id: 'assistant-31b',
    title: '31B Assistant',
    role: 'Main patch author',
    command: 'gemma-4-31b-code-style-lora-run-016',
  },
  {
    id: 'python-reviewer',
    title: 'Python',
    role: 'Backend boundaries, startup config, provider failures',
    command: 'python-reviewer adapter',
  },
  {
    id: 'react-reviewer',
    title: 'React',
    role: 'Components, hooks, loading/error UI',
    command: 'react-reviewer adapter',
  },
  {
    id: 'typescript-reviewer',
    title: 'TypeScript',
    role: 'Typed API clients and response contracts',
    command: 'typescript-reviewer adapter',
  },
  {
    id: 'vue-reviewer',
    title: 'Vue',
    role: 'Vue state, component boundaries, Vue Test Utils coverage',
    command: 'vue-reviewer adapter',
  },
  {
    id: 'cpp-reviewer',
    title: 'C++',
    role: 'Native correctness, ownership, UB, CMake, and tests',
    command: 'codex cloud reviewer',
  },
  {
    id: 'java-reviewer',
    title: 'Java',
    role: 'JVM correctness, null-safety, concurrency, build, and tests',
    command: 'codex cloud reviewer',
  },
  {
    id: 'sql-reviewer',
    title: 'SQL',
    role: 'Postgres, Supabase, RLS, migration safety',
    command: 'sql-reviewer adapter',
  },
  {
    id: 'docker-ci-reviewer',
    title: 'Docker/CI',
    role: 'Runtime secrets, build checks, deployment safety',
    command: 'docker-ci-reviewer adapter',
  },
  {
    id: 'orchestration-reviewer',
    title: 'Orchestration',
    role: 'Retrieval, routing, verifier loop, patch ownership',
    command: 'orchestration-reviewer adapter',
  },
  {
    id: 'testing-reviewer',
    title: 'Testing',
    role: 'Unit/integration/e2e boundary and regression coverage',
    command: 'testing-reviewer adapter',
  },
  {
    id: 'codex-frontend-reviewer',
    title: 'Codex Frontend',
    role: 'High-accuracy frontend and UX review on bounded repo bundle',
    command: 'codex specialist reviewer',
  },
  {
    id: 'codex-accessibility-reviewer',
    title: 'Codex A11y',
    role: 'Keyboard, focus, semantics, reduced motion, and screen-reader review',
    command: 'codex specialist reviewer',
  },
  {
    id: 'codex-testing-reviewer',
    title: 'Codex Testing',
    role: 'Coverage, regression, smoke, and verification review',
    command: 'codex specialist reviewer',
  },
  {
    id: 'codex-deployment-reviewer',
    title: 'Codex Deploy',
    role: 'Build, dependency, asset, CI, and deployment risk review',
    command: 'codex specialist reviewer',
  },
  {
    id: 'codex-synthesis',
    title: 'Codex Synthesis',
    role: 'Final deduped senior review summary',
    command: 'codex final synthesis',
  },
]

const request = ref('')
const repoContext = ref('')
const repoTarget = ref('/home/mboard76/nvidia-workbench/code-assistant-lora')
const runId = ref('idle')
const selectedPrimaryId = ref<'codex' | 'assistant-31b'>('codex')
const runMode = ref<'build' | 'repo-review'>('build')
const activeAgentId = ref('codex')
const terminalEls = ref<Record<string, HTMLElement | null>>({})
let eventStream: EventSource | null = null
const agents = reactive<Agent[]>(
  agentSeeds.map((agent) => ({
    ...agent,
    status: 'idle',
    lines: ['$ waiting for request'],
    review: null,
  })),
)
const reviewerModes = reactive<Record<string, ReviewerMode>>({
  'python-reviewer': 'local',
  'react-reviewer': 'local',
  'typescript-reviewer': 'local',
  'vue-reviewer': 'local',
  'cpp-reviewer': 'cloud',
  'java-reviewer': 'cloud',
  'sql-reviewer': 'local',
  'docker-ci-reviewer': 'local',
  'orchestration-reviewer': 'local',
  'testing-reviewer': 'local',
})
const reviewerEnabled = reactive<Record<string, boolean>>({
  'python-reviewer': true,
  'react-reviewer': true,
  'typescript-reviewer': true,
  'vue-reviewer': true,
  'cpp-reviewer': true,
  'java-reviewer': true,
  'sql-reviewer': true,
  'docker-ci-reviewer': true,
  'orchestration-reviewer': true,
  'testing-reviewer': true,
})
const cloudOnlyReviewers = new Set(['cpp-reviewer', 'java-reviewer'])

const activeAgent = computed(() => agents.find((agent) => agent.id === activeAgentId.value) ?? agents[0])
const primaryAgents = computed(() => agents.slice(0, 2))
const selectedPrimaryAgent = computed(
  () => primaryAgents.value.find((agent) => agent.id === selectedPrimaryId.value) ?? agents[0],
)
const reviewerAgents = computed(() => agents.slice(2))
const localReviewerAgents = computed(() => reviewerAgents.value.filter((agent) => !agent.id.startsWith('codex-')))
const codexReviewerAgents = computed(() => reviewerAgents.value.filter((agent) => agent.id.startsWith('codex-')))
const enabledBuildReviewers = computed(() => localReviewerAgents.value.filter((agent) => reviewerEnabled[agent.id] !== false))
const visibleReviewers = computed(() => (runMode.value === 'repo-review' ? codexReviewerAgents.value : enabledBuildReviewers.value))
const visibleAgents = computed(() => [selectedPrimaryAgent.value, ...visibleReviewers.value])
const completedCount = computed(() => visibleAgents.value.filter((agent) => agent.status === 'done').length)
const runningCount = computed(() => visibleAgents.value.filter((agent) => agent.status === 'running').length)
const reviseCount = computed(
  () => visibleReviewers.value.filter((agent) => agent.review?.verdict === 'revise' || agent.review?.verdict === 'block').length,
)
const reviewSummaries = computed(() =>
  visibleReviewers.value
    .filter((agent) => agent.review)
    .sort((left, right) => {
      if (left.id === 'codex-synthesis') return -1
      if (right.id === 'codex-synthesis') return 1
      return 0
    }),
)

function reviewerPhase(status: AgentStatus) {
  if (status === 'running') {
    return 'reviewing'
  }
  if (status === 'done' || status === 'blocked') {
    return 'complete'
  }
  return 'waiting'
}

function verdictLabel(agent: Agent) {
  return agent.review?.verdict ?? reviewerPhase(agent.status)
}

function verdictClass(agent: Agent) {
  return agent.review?.verdict ?? agent.status
}

function reviewerMode(agentId: string) {
  return reviewerModes[agentId] ?? 'cloud'
}

function isCloudOnlyReviewer(agentId: string) {
  return cloudOnlyReviewers.has(agentId)
}

function setReviewerMode(agentId: string, mode: ReviewerMode) {
  if (mode === 'local' && isCloudOnlyReviewer(agentId)) {
    return
  }
  reviewerModes[agentId] = mode
}

function toggleReviewer(agentId: string) {
  reviewerEnabled[agentId] = reviewerEnabled[agentId] === false
}

function stamp() {
  return new Date().toLocaleTimeString([], { hour12: false })
}

function resetAgents() {
  for (const agent of agents) {
    agent.status = 'idle'
    agent.lines = ['$ waiting for request']
    agent.review = null
  }
}

function append(agent: Agent, line: string) {
  agent.lines.push(`[${stamp()}] ${line}`)
  void scrollAgent(agent.id)
}

function setTerminalRef(agentId: string, element: unknown) {
  terminalEls.value[agentId] = element instanceof HTMLElement ? element : null
}

async function scrollAgent(agentId: string) {
  await nextTick()
  const terminal = terminalEls.value[agentId]
  if (terminal) {
    terminal.scrollTop = terminal.scrollHeight
  }
}

function selectPrimary(agentId: string) {
  if (agentId === 'codex' || agentId === 'assistant-31b') {
    selectedPrimaryId.value = agentId
    activeAgentId.value = agentId
    void scrollAgent(agentId)
  }
}

function startRun() {
  void submitRun()
}

async function submitRun() {
  const task = request.value.trim()
  if (!task) {
    runId.value = 'missing request'
    return
  }

  resetAgents()
  runId.value = `run-${Date.now().toString().slice(-6)}`
  activeAgentId.value = selectedPrimaryId.value

  const primary = selectedPrimaryAgent.value
  primary.status = 'queued'
  primary.lines = [`$ submit ${selectedPrimaryId.value} ${runId.value}`, `[${stamp()}] waiting for backend`]
  void scrollAgent(primary.id)
  for (const agent of visibleReviewers.value) {
    agent.status = 'queued'
    agent.lines = [
      `$ watch ${agent.id}`,
      `[${stamp()}] ${runMode.value === 'repo-review' ? 'cloud mode: waiting for bounded review bundle' : `${reviewerMode(agent.id)} mode: waiting for candidate handoff`}`,
    ]
    void scrollAgent(agent.id)
  }

  eventStream?.close()

  try {
    const response = await fetch(`${apiBase()}/api/runs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: selectedPrimaryId.value === 'codex' ? 'codex' : 'gemma',
        repo: repoTarget.value,
        request: task,
        context: repoContext.value,
        mode: runMode.value,
        reviewerModes: { ...reviewerModes },
        enabledReviewerIds: localReviewerAgents.value
          .filter((agent) => reviewerEnabled[agent.id] !== false)
          .map((agent) => agent.id),
      }),
    })
    if (!response.ok) {
      throw new Error(`backend returned ${response.status}`)
    }
    const body = (await response.json()) as { runId: string }
    runId.value = body.runId
    eventStream = new EventSource(`${apiBase()}/api/runs/${body.runId}/events`)
    eventStream.onmessage = (event) => {
      const payload = JSON.parse(event.data) as {
        agentId?: string
        line?: string
        status?: AgentStatus
        review?: ReviewSummary
        done?: boolean
      }
      if (payload.done) {
        eventStream?.close()
        eventStream = null
        return
      }
      if (!payload.agentId || (!payload.line && !payload.review)) {
        return
      }
      const agent = agents.find((item) => item.id === payload.agentId)
      if (!agent) {
        return
      }
      if (payload.status) {
        agent.status = payload.status
      }
      if (payload.review) {
        agent.review = payload.review
      }
      if (payload.line) {
        append(agent, payload.line)
      }
    }
    eventStream.onerror = () => {
      append(primary, 'event stream disconnected')
      primary.status = primary.status === 'done' ? 'done' : 'blocked'
      eventStream?.close()
      eventStream = null
    }
  } catch (error) {
    append(primary, `backend error: ${error instanceof Error ? error.message : String(error)}`)
    primary.status = 'blocked'
  }
}

function apiBase() {
  const protocol = window.location.protocol
  return `${protocol}//${window.location.hostname}:8787`
}
</script>

<template>
  <main class="shell">
    <section class="topbar">
      <div>
        <h1>Multi-Agent Console</h1>
      </div>
      <div class="run-strip">
        <span>{{ runId }}</span>
        <span>{{ runningCount }} running</span>
        <span>{{ reviseCount }} revise</span>
        <span>{{ completedCount }}/{{ visibleAgents.length }} done</span>
      </div>
    </section>

    <section class="workspace">
      <section class="assistant-rail">
        <form class="request-panel" @submit.prevent="startRun">
          <div class="model-switch" aria-label="Primary model">
            <button
              v-for="agent in primaryAgents"
              :key="agent.id"
              :class="{ selected: selectedPrimaryId === agent.id }"
              type="button"
              @click="selectPrimary(agent.id)"
            >
              {{ agent.title }}
            </button>
          </div>
          <div class="model-switch" aria-label="Run mode">
            <button
              :class="{ selected: runMode === 'build' }"
              type="button"
              @click="runMode = 'build'"
            >
              Build
            </button>
            <button
              :class="{ selected: runMode === 'repo-review' }"
              type="button"
              @click="runMode = 'repo-review'"
            >
              Repo Review
            </button>
          </div>
          <section v-if="runMode === 'build'" class="reviewer-picker" aria-label="Reviewer panes">
            <div class="picker-title">
              <strong>Reviewers</strong>
              <span>{{ enabledBuildReviewers.length }}/{{ localReviewerAgents.length }}</span>
            </div>
            <button
              v-for="agent in localReviewerAgents"
              :key="agent.id"
              type="button"
              :class="{ selected: reviewerEnabled[agent.id] !== false }"
              @click="toggleReviewer(agent.id)"
            >
              {{ agent.title }}
            </button>
          </section>
          <label>
            Repo
            <input
              v-model="repoTarget"
              placeholder="/path/to/repo or https://git-host/repo.git"
            />
          </label>
          <label>
            Request
            <textarea
              v-model="request"
              rows="4"
              placeholder="Build the app..."
            />
          </label>
          <label>
            Context
            <textarea
              v-model="repoContext"
              rows="3"
              placeholder="Relevant files, checks, or diff."
            />
          </label>
          <button type="submit">Submit</button>
        </form>

        <section class="assistant-terminal">
          <article class="primary-terminal active">
            <div class="terminal-title">
              <div>
                <span class="dot" :class="selectedPrimaryAgent.status" />
                <strong>{{ selectedPrimaryAgent.title }}</strong>
              </div>
              <code>{{ selectedPrimaryAgent.command }}</code>
            </div>
            <pre :ref="(element) => setTerminalRef(selectedPrimaryAgent.id, element)">{{ selectedPrimaryAgent.lines.join('\n') }}</pre>
          </article>
        </section>
      </section>

      <section class="reviewer-grid">
        <article class="summary-card">
          <div class="summary-title">
            <strong>Review Summary</strong>
            <span>{{ reviewSummaries.length }}/{{ visibleReviewers.length }}</span>
          </div>
          <div v-if="reviewSummaries.length" class="summary-list">
            <section
              v-for="agent in reviewSummaries"
              :key="agent.id"
              class="summary-item"
              :class="agent.review?.verdict"
            >
              <div>
                <strong>{{ agent.title }}</strong>
                <span>{{ agent.review?.verdict }}</span>
              </div>
              <p v-if="agent.review?.findings[0]">{{ agent.review.findings[0] }}</p>
              <p v-else-if="agent.review?.suggested_fix">{{ agent.review.suggested_fix }}</p>
              <p v-else>No blocking findings.</p>
            </section>
          </div>
          <p v-else class="summary-empty">Reviewer verdicts will appear here as they finish.</p>
        </article>
        <article
          v-for="agent in visibleReviewers"
          :key="agent.id"
          class="terminal-card"
          :class="{ active: agent.id === activeAgentId }"
          @click="activeAgentId = agent.id"
        >
          <div class="terminal-title">
            <div>
              <span class="dot" :class="agent.status" />
              <strong>{{ agent.title }}</strong>
              <span class="phase" :class="verdictClass(agent)">{{ verdictLabel(agent) }}</span>
            </div>
            <div
              v-if="runMode === 'build'"
              class="reviewer-mode"
              :class="{ 'cloud-only': isCloudOnlyReviewer(agent.id) }"
              aria-label="Reviewer model"
            >
              <button
                v-if="!isCloudOnlyReviewer(agent.id)"
                :class="{ selected: reviewerMode(agent.id) === 'local' }"
                type="button"
                @click.stop="setReviewerMode(agent.id, 'local')"
              >
                Local
              </button>
              <button
                :class="{ selected: reviewerMode(agent.id) === 'cloud' }"
                type="button"
                @click.stop="setReviewerMode(agent.id, 'cloud')"
              >
                Cloud
              </button>
            </div>
            <code v-else>Cloud</code>
          </div>
          <section v-if="agent.review" class="review-verdict" :class="agent.review.verdict">
            <div class="verdict-row">
              <strong>{{ agent.review.verdict }}</strong>
              <span>{{ agent.review.findings.length }} findings</span>
              <span>{{ agent.review.missing_checks.length }} checks</span>
            </div>
            <p v-if="agent.review.findings[0]">{{ agent.review.findings[0] }}</p>
            <p v-else-if="agent.review.suggested_fix">{{ agent.review.suggested_fix }}</p>
          </section>
          <pre :ref="(element) => setTerminalRef(agent.id, element)">{{ agent.lines.join('\n') }}</pre>
        </article>
      </section>
    </section>
  </main>
</template>
