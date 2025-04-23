import torch
from torch import nn


class FactorizationMachine(nn.Module):
    def __init__(self, num_inputs, num_factors):
        """
        Constructor for FactorizationMachine.

        Parameters
        ----------
        num_inputs : int
            The number of input features.
        num_factors : int
            The number of factors in the factorization machine.
        """
        super(FactorizationMachine, self).__init__()
        self.embedding = nn.Embedding(num_inputs + 1, num_factors, padding_idx=3931)
        self.embedding.weight.data.uniform_(-0.1, 0.1)
        torch.nn.init.xavier_normal_(self.embedding.weight.data, gain=1e-3)
        self.linear_layer = nn.Embedding(num_inputs + 1, 1, padding_idx=3931)
        self.bias = nn.Parameter(data=torch.rand(1))
        self.output_layer = nn.Linear(1, 5)

    def forward(self, x):
        """
        Forward pass of the FactorizationMachine.

        Parameters
        ----------
        x : torch.Tensor
            A tensor of shape (batch_size, num_inputs) containing the input features.

        Returns
        -------
        out : torch.Tensor
            A tensor of shape (batch_size) containing the output ratings.
        """
        emb = self.embedding(x)
        pow_of_sum = emb.sum(dim=1, keepdim=True).pow(2).sum(dim=2)
        sum_of_pow = emb.pow(2).sum(dim=1, keepdim=True).sum(dim=2)
        out_inter = 0.5 * (pow_of_sum - sum_of_pow)
        out_lin = self.linear_layer(x).sum(1)
        out = out_inter + out_lin + self.bias

        out = self.output_layer(out.unsqueeze(-1))
        out = nn.functional.softmax(out, dim=-1)
        return torch.clip(out.squeeze(), min=-2, max=2)
