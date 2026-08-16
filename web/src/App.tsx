import { Route, Routes } from "react-router-dom";
import AuthGuard from "./components/AuthGuard";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Pult from "./pages/Pult";
import Transactions from "./pages/Transactions";
import Accounts from "./pages/Accounts";
import ImportC24 from "./pages/ImportC24";
import Debts from "./pages/Debts";
import Investments from "./pages/Investments";
import Overview from "./pages/Overview";
import Goals from "./pages/Goals";
import Tasks from "./pages/Tasks";
import Notes from "./pages/Notes";
import Settings from "./pages/Settings";
import Calibrate from "./pages/Calibrate";
import Categories from "./pages/Categories";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<AuthGuard><Layout /></AuthGuard>}>
        <Route path="/" element={<Pult />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/import" element={<ImportC24 />} />
        <Route path="/debts" element={<Debts />} />
        <Route path="/investments" element={<Investments />} />
        <Route path="/overview" element={<Overview />} />
        <Route path="/goals" element={<Goals />} />
        <Route path="/tasks" element={<Tasks />} />
        <Route path="/notes" element={<Notes />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/calibrate" element={<Calibrate />} />
        <Route path="/categories" element={<Categories />} />
      </Route>
    </Routes>
  );
}
