import numpy as np

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def linear(X,W,b):
    return np.dot(X,W) + b

def bc_loss(y_true, y_pred):
    return -(y_true * np.log(y_pred) + (1 - y_true) * np.log(1 - y_pred)).mean()

def train(y_raw, name,input):
    # One target per row, so this stays (4, 1) and matches the one output neuron.
    x = input
    y = y_raw.reshape(-1, 1)
    W = np.random.randn(2, 1) # 1 layer of weights
    b = np.random.randn(1) # 1 layer of bias
    learning_rate = 0.1
    m = x.shape[0]

    for epoch in range(5001):
        output = sigmoid(linear(x, W, b))
        # dL/dz for mean binary cross-entropy through a sigmoid.
        dZ = (output - y) / m
        # dL/dW = X^T @ dZ, dL/db = sum of dZ over the rows.
        W -= learning_rate * np.dot(x.T, dZ)
        b -= learning_rate * dZ.sum(axis=0)

        if epoch % 1000 == 0:
            loss = bc_loss(y, output)
            print(f'{name} epoch {epoch} loss: {loss:.4f}')
            print(f'Predicted output: {output.ravel()}')

if __name__ == "__main__":
    x = np.array([[0.0,0.0], 
                [0.0,1.0], 
                [1.0,0.0], 
                [1.0,1.0]])
    y_XOR = np.array([0.0, 
                1.0, 
                1.0, 
                0.0])
    y_AND = np.array([0.0, 
                0.0, 
                0.0, 
                1.0])

    np.set_printoptions(suppress=True, precision=4)

    train(y_AND, 'AND',x)
    print('--------------------------------')
    train(y_XOR, 'XOR',x)


    '''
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
    '''
