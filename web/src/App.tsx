import { Navigate, Route, Routes } from "react-router-dom";
import AuthGuard from "./components/AuthGuard";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Pult from "./pages/Pult";
import Finance from "./pages/Finance";
import Transactions from "./pages/Transactions";
import Accounts from "./pages/Accounts";
import ImportC24 from "./pages/ImportC24";
import Debts from "./pages/Debts";
import Investments from "./pages/Investments";
import Overview from "./pages/Overview";
import GoalsSection from "./pages/goals/GoalsSection";
import GoalsIndex from "./pages/goals/GoalsIndex";
import GoalsView from "./pages/goals/GoalsView";
import GoalView from "./pages/goals/GoalView";
import BoardView from "./pages/goals/BoardView";
import ListView from "./pages/goals/ListView";
import CalendarView from "./pages/goals/CalendarView";
import AllTasksView from "./pages/goals/AllTasksView";
import Obligations from "./pages/Obligations";
import Notes from "./pages/Notes";
import Settings from "./pages/Settings";
import Calibrate from "./pages/Calibrate";
import Categories from "./pages/Categories";
import { LEGACY_REDIRECTS } from "./lib/nav";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<AuthGuard><Layout /></AuthGuard>}>
        <Route path="/" element={<Pult />} />
        <Route path="/finance" element={<Finance />}>
          <Route index element={<Navigate to="/finance/overview" replace />} />
          <Route path="overview" element={<Overview />} />
          <Route path="transactions" element={<Transactions />} />
          <Route path="accounts" element={<Accounts />} />
          <Route path="categories" element={<Categories />} />
          <Route path="investments" element={<Investments />} />
          <Route path="debts" element={<Debts />} />
          <Route path="import" element={<ImportC24 />} />
          <Route path="calibrate" element={<Calibrate />} />
        </Route>
        {/* «Цели» — раздел с досками. Цель здесь и есть проект верхнего
            уровня, поэтому список целей — такой же вид, как доска. */}
        <Route path="/goals" element={<GoalsSection />}>
          <Route index element={<GoalsIndex />} />
          <Route path="goals" element={<GoalsView />} />
          <Route path="all" element={<AllTasksView />} />
          <Route path="g/:goalId" element={<GoalView />} />
          <Route path="b/:boardId" element={<BoardView />} />
          <Route path="b/:boardId/list" element={<ListView />} />
          <Route path="b/:boardId/calendar" element={<CalendarView />} />
        </Route>
        {/* Как /notes ниже — не в главной навигации, только по прямой
            ссылке: сюда ведёт блок «Обязательства» на Пульте. */}
        <Route path="/obligations" element={<Obligations />} />
        <Route path="/settings" element={<Settings />} />
        {Object.entries(LEGACY_REDIRECTS).map(([from, to]) => (
          <Route key={from} path={from} element={<Navigate to={to} replace />} />
        ))}
        {/* Архив: из навигации убраны (§2 фазы 1), по прямому адресу доступны. */}
        <Route path="/notes" element={<Notes />} />
        {/* Неизвестный адрес — на Пульт, а не пустой экран без навигации:
            PWA на телефоне легко открыть по протухшей/битой ссылке. */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
