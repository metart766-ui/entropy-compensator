export function quarterLabel(quarter) {
  return Math.floor(quarter / 4) + 'Q' + (quarter % 4 + 1);
}

function readObservations(csv) {
  return csv.trim().split(/\r?\n/).slice(1).map((line) => {
    const [date, assisted, saved] = line.split(',');
    const [year, month] = date.split('-').map(Number);
    return {
      quarter: year * 4 + (month - 1) / 3,
      assisted: Number(assisted) / 100,
      saved: Number(saved) / 100,
    };
  });
}

function mean(values) {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function fitCoverage(observations, { ceiling, growth_multiplier: multiplier }) {
  const anchor = observations.at(-1);
  const years = observations.map(({ quarter }) => (quarter - anchor.quarter) / 4);
  const logits = observations.map(({ assisted }) => Math.log(assisted / (ceiling - assisted)));
  const meanYear = mean(years);
  const meanLogit = mean(logits);
  const covariance = years.reduce((sum, year, i) => sum + (year - meanYear) * (logits[i] - meanLogit), 0);
  const variance = years.reduce((sum, year) => sum + (year - meanYear) ** 2, 0);
  return { anchor: anchor.quarter, ceiling, intercept: logits.at(-1), slope: multiplier * covariance / variance };
}

function coverageAt(fit, quarter) {
  const logOdds = fit.intercept + fit.slope * (quarter - fit.anchor) / 4;
  return fit.ceiling / (1 + Math.exp(-logOdds));
}

export function calibrateAiForecast(csv, scenarios) {
  const observations = readObservations(csv);
  const fits = Object.fromEntries(Object.entries(scenarios.adoption).map(([name, config]) => [
    name, fitCoverage(observations, config),
  ]));
  const gains = observations.map(({ assisted, saved }) => saved / assisted).sort((a, b) => a - b);
  const middle = Math.floor(gains.length / 2);
  const gain = gains.length % 2 ? gains[middle] : (gains[middle - 1] + gains[middle]) / 2;

  return { observations, fits, gain, retention: scenarios.retention };
}

// Mirrors the quarterly update in ai_compensation_forecast.py.
export function forecastAiWork(model, adoption, delegation, decayMultiplier, lastQuarter) {
  const fit = model.fits[adoption];
  const { recovery_per_year: recovery, decay_per_year: decay, coaching_gain: coaching } = model.retention;
  const effectiveDecay = decay * decayMultiplier;
  const rows = [];
  let ability = 1;

  for (let quarter = fit.anchor; quarter <= lastQuarter; quarter += 1) {
    if (quarter > fit.anchor) {
      const midpointCoverage = coverageAt(fit, quarter - 0.5);
      const practiceTarget = 1 + coaching * midpointCoverage * (1 - delegation);
      const adjustment = recovery + effectiveDecay * midpointCoverage * delegation;
      const equilibrium = recovery * practiceTarget / adjustment;
      ability = equilibrium + (ability - equilibrium) * Math.exp(-adjustment / 4);
    }

    const assisted = coverageAt(fit, quarter);
    const withAi = 1 - assisted + assisted * ((1 - delegation) * ability + delegation + model.gain);
    const withoutAi = 1 - assisted + assisted * ability;
    rows.push({
      quarter,
      assisted,
      delegated: assisted * delegation,
      skill: ability * 100,
      loss: (withAi - withoutAi) / withAi,
    });
  }

  return rows;
}
