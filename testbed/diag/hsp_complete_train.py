"""Train a graph/set function-node scoring head from development layout banks."""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CompleteLayoutScores
from testbed.diag.hsp_imitation import features

DATA = ROOT / 'results/host-network/outcome-labels/cells'
OUT = ROOT / 'results/host-network/complete-layout-training'
APPS = ('690.ml', '660.map-reduce', '650.vid', '680.excamera')
LEVELS = ('low', 'medium', 'high')


def load(seed):
    rows = []
    for app in APPS:
        for level in LEVELS:
            path = DATA / f'{app}.s{seed}.{level}.json'
            record = json.loads(path.read_text())
            row = record['observation']
            target = np.asarray(row['target_layout'], dtype=float)
            rows.append((features(row), torch.tensor(row['current_layout'], dtype=torch.float32),
                         torch.tensor(target / target.sum(axis=0, keepdims=True), dtype=torch.float32)))
    return rows


def main():
    torch.set_num_threads(1)
    torch.manual_seed(17)
    train = [row for seed in (421, 422, 423) for row in load(seed)]
    validation = load(424)
    model = CompleteLayoutScores()
    optimizer = torch.optim.AdamW(model.parameters(), lr=.0005)
    history = []
    for epoch in range(8):
        model.train()
        losses = []
        for index in torch.randperm(len(train)).tolist():
            sample, current, target = train[index]
            optimizer.zero_grad()
            scores = model(sample, current)
            loss = -(target * F.log_softmax(scores, dim=0)).sum(dim=0).mean()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            optimizer.step()
            losses.append(float(loss.detach()))
        model.eval()
        with torch.no_grad():
            val = [float(-(target * F.log_softmax(model(sample, current), dim=0)).sum(dim=0).mean())
                   for sample, current, target in validation]
        history.append({'epoch': epoch + 1, 'train_loss': float(np.mean(losses)), 'validation_loss': float(np.mean(val))})
        print(history[-1], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    torch.save({'model': model.state_dict(), 'seed': 17, 'epochs': 8}, OUT / 'model.pt')
    (OUT / 'training.json').write_text(json.dumps({'training_seeds': [421, 422, 423], 'validation_seed': 424,
                                                   'examples': len(train), 'validation_examples': len(validation),
                                                   'history': history}, indent=2))


if __name__ == '__main__':
    main()
