import { createRouter, createWebHistory } from 'vue-router'
import Home from '../views/Home.vue'
import Process from '../views/MainView.vue'
import SimulationView from '../views/SimulationView.vue'
import SimulationRunView from '../views/SimulationRunView.vue'
import ReportView from '../views/ReportView.vue'
import InteractionView from '../views/InteractionView.vue'
import TransactionView from '../views/TransactionView.vue'
import ReasoningCheckView from '../views/ReasoningCheckView.vue'
import DemoView from '../views/DemoView.vue'
import Landing1 from '../views/landing/Landing1.vue'
import Landing2 from '../views/landing/Landing2.vue'
import Landing3 from '../views/landing/Landing3.vue'
import Landing4 from '../views/landing/Landing4.vue'
import Landing5 from '../views/landing/Landing5.vue'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: Home
  },
  // Landing variations
  { path: '/1', name: 'Landing1', component: Landing1 },
  { path: '/2', name: 'Landing2', component: Landing2 },
  { path: '/3', name: 'Landing3', component: Landing3 },
  { path: '/4', name: 'Landing4', component: Landing4 },
  { path: '/5', name: 'Landing5', component: Landing5 },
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
