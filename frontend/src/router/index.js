import { createRouter, createWebHistory } from 'vue-router'
import Home from '../views/Home.vue'
import Process from '../views/MainView.vue'
import SimulationView from '../views/SimulationView.vue'
import SimulationRunView from '../views/SimulationRunView.vue'
import ReportView from '../views/ReportView.vue'
import InteractionView from '../views/InteractionView.vue'
import ChainView from '../views/ChainView.vue'
import TransactionView from '../views/TransactionView.vue'
import ReasoningCheckView from '../views/ReasoningCheckView.vue'
import DemoView from '../views/DemoView.vue'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: Home
  },
  {
    path: '/process/:projectId',
    name: 'Process',
    component: Process,
    props: true
  },
  {
    path: '/simulation/:simulationId',
    name: 'Simulation',
    component: SimulationView,
    props: true
  },
  {
    path: '/simulation/:simulationId/start',
    name: 'SimulationRun',
    component: SimulationRunView,
    props: true
  },
  {
    path: '/report/:reportId',
    name: 'Report',
    component: ReportView,
    props: true
  },
  {
    path: '/interaction/:reportId',
    name: 'Interaction',
    component: InteractionView,
    props: true
  },
  {
    path: '/chain/:simulationId?',
    name: 'Chain',
    component: ChainView
  },
  {
    // ?sim=<simulation id>: which audit trail to match the transaction against
    path: '/tx/:signature',
    name: 'Transaction',
    component: TransactionView,
    props: true
  },
  {
    // Scripted walkthrough of one full run: "Is 4 a good private key?"
    path: '/demo',
    name: 'Demo',
    component: DemoView
  },
  {
    path: '/reasoning/:simulationId',
    name: 'ReasoningCheck',
    component: ReasoningCheckView
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
