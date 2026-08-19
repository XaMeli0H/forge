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
import Goals from "./pages/Goals";
import Obligations from "./pages/Obligations";
import Tasks from "./pages/Tasks";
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
        <Route path="/goals" element={<Goals />} />
        {/* Как /tasks и /notes ниже — не в главной навигации, только по
            прямой ссылке: сюда ведёт блок «Обязательства» на Пульте. */}
        <Route path="/obligations" element={<Obligations />} />
        <Route path="/settings" element={<Settings />} />
        {Object.entries(LEGACY_REDIRECTS).map(([from, to]) => (
          <Route key={from} path={from} element={<Navigate to={to} replace />} />
        ))}
        {/* Архив: из навигации убраны (§2 фазы 1), по прямому адресу доступны. */}
        <Route path="/tasks" element={<Tasks />} />
        <Route path="/notes" element={<Notes />} />
        {/* Неизвестный адрес — на Пульт, а не пустой экран без навигации:
            PWA на телефоне легко открыть по протухшей/битой ссылке. */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
