/** The E* that a model predicts at each temperature and frequency. Kept closed, because there are many rows. */
export default function Predicted({ name, temps, frequency, gStar, E }: { name: string; temps: number[]; frequency: number[]; gStar?: number[]; E: number[] }) {
  return (
    <details><summary>Predicted E* at {E.length} points</summary>
      <div className="tw readings"><table className="t" aria-label={`E* predicted by ${name}`}><thead><tr><th className="n">Temperature (°F)</th><th className="n">Frequency (Hz)</th>{gStar && <th className="n">Binder G* (psi)</th>}<th className="n">Predicted E* (psi)</th></tr></thead>
        <tbody>{E.map((e, i) => <tr key={i}><td className="n">{Number(temps[i].toFixed(1))}</td><td className="n">{Number(frequency[i].toPrecision(4))}</td>{gStar && <td className="n">{Number(gStar[i].toPrecision(5)).toLocaleString("en-US")}</td>}<td className="n">{Math.round(e).toLocaleString("en-US")}</td></tr>)}</tbody></table></div></details>
  );
}
