# ensemble_model.py
import torch
import torch.nn as nn
from typing import List, Dict
import os

class EnsembleTradingModel(nn.Module):
    """Kombinera flera HRM-modeller för robusthet"""
    
    def __init__(self, model_configs: List[Dict]):
        super().__init__()
        
        # Ladda flera förtränade modeller
        self.models = nn.ModuleList()
        self.model_weights = []
        
        for config in model_configs:
            model = self._load_model(config['path'])
            weight = config.get('weight', 1.0)
            
            self.models.append(model)
            self.model_weights.append(weight)
        
        # Meta-learner för att kombinera predictions
        self.meta_learner = nn.Sequential(
            nn.Linear(len(self.models) * 3, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 3)  # wait, short, long
        )
        
        # Uncertainty estimation
        self.uncertainty_head = nn.Linear(32, 1)
        
    def forward(self, x, return_uncertainty=True):
        """Forward med uncertainty estimation"""
        
        predictions = []
        
        # Kör alla modeller
        for model in self.models:
            with torch.no_grad():
                pred = model(x)
                predictions.append(pred)
        
        # Stack predictions
        ensemble_preds = torch.stack(predictions, dim=1)
        
        # Weighted average
        weights = torch.tensor(self.model_weights).to(x.device)
        weighted_preds = (ensemble_preds * weights.view(1, -1, 1)).sum(dim=1)
        
        # Meta-learner refinement
        combined = torch.cat([p.flatten() for p in predictions], dim=-1)
        refined_pred = self.meta_learner(combined)
        
        if return_uncertainty:
            # Beräkna uncertainty från ensemble disagreement
            uncertainty = ensemble_preds.std(dim=1).mean(dim=-1)
            
            # Refined uncertainty
            refined_uncertainty = self.uncertainty_head(
                self.meta_learner[:-1](combined)
            ).squeeze()
            
            total_uncertainty = (uncertainty + refined_uncertainty) / 2
            
            return refined_pred, total_uncertainty
        
        return refined_pred
    
    def _load_model(self, path):
        """Load a pretrained model"""
        if os.path.exists(path):
            model = torch.load(path, map_location='cpu')
            model.eval()
            return model
        else:
            # Return a dummy model for now if path doesn't exist
            return nn.Sequential(
                nn.Linear(100, 64),
                nn.ReLU(),
                nn.Linear(64, 3)
            )