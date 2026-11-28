import numpy as np


class Neuron:
    def __init__(self, weights, bias):
        self.weights = weights
        self.bias = bias

    def feedforward(self, inputs):
        total = 0
        for i in range(len(inputs)):
            total += inputs[i] * self.weights[i]
        return total + self.bias

class NeuralNetwork:
    def __init__(self):
        self.h1 = Neuron([0.5, 0.5, -0.5], 3.0)
        self.h2 = Neuron([0.5, 0.5, -0.5], 3.0)
        self.o1 = Neuron([1.0, 1.0, -1.0], 3.0)

    def feedforward(self, x):
        out_h1 = self.h1.feedforward(x)
        out_h2 = self.h2.feedforward(x)
        out_o1 = self.o1.feedforward([out_h1, out_h2])
        return out_o1

#network = NeuralNetwork()
#x = np.array([2.0, 3.0])
#print(network.feedforward(x))

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def linear(X,W,b):
    return np.dot(X,W) + b

if __name__ == "__main__":
    W = [[0.5, -0.2],
        [0.1,  0.3]]
    b = [0.1, 
        -0.1]

    x = np.array([[0.0,0.0], 
                [0.0,1.0], 
                [1.0,0.0], 
                [1.0,1.0]])
    y = np.array([0.0, 
                1.0, 
                1.0, 
                0.0])

    print(f'x shape is: {x.shape}')
    print(f'y shape is: {y.shape}')
    print(f'W shape is: {np.array(W).shape}')
    print(f'b shape is: {np.array(b).shape}')
    print(f'--------------------------------')
    output = linear(x,W,b)
    np.set_printoptions(suppress=True, precision=4)
    print(f'Linear output is: \n {output}')
    print(f'Sigmoid of the row [0.6,-0.3] is: \n {sigmoid(output[2])}')
